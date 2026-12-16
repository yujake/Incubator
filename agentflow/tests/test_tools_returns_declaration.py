"""`ToolSpec.returns` 的反真空门：声明必须机器可读，且必须是实现的子集。

## 这个文件修的是什么

仓库里早就有一条判据 `tests/test_tools_audit_fixes.py::declared_keys`：```python def declared_keys(returns: str) -> set[str]: return set(re.findall(r"'([a-z_][a-z0-9_]*)'", returns))```它只抓单引号键，下游断言是 ``declared - actual == set()``。于是任何不带引号的写法（``data={src, dst}``、``{question_id, from, to}``、``data=整数行数。``）都被抽成空集 —— 而空集永远是子集 ⇒ 判据真空通过，那条「docstring 与实现一致」的审计结论在这些工具上从来没有被执行过。本轮实测（`D
:\\Incubator\\temp\\_probe_returns_parse.py`）：2026-10-13 的读数 —— 当时 55 个工具里 36 个（65%）的 ``returns=`` 非空却抽不出任何键。这个文件就是为这 36 个工具补上的门（当时那个数；今天的规模见 `TOOL_COUNT`，有一条判据 `tests/test_the_returns_declaration_file_counts_match_the_disk.py` 钉着这一格）。

## 三条断言，以及它们各自不能证明什么

1. `test_every_tool_returns_declaration_is_machine_readable`
—— 声明必须能被 `parse_declared_keys` 判成 `parsed`（键集合非空），除非它在 `NO_KEY_SET_EXEMPTIONS` 里（每条带「为什么它没有键集合」的理由）。它不能证明「声明的键是对的」
—— 那是第 2 条的事。`test_declared_keys_are_a_subset_of_what_the_handler_actually_returns`
—— 对全部工具各跑一次（临时 store/workspace + 类型正确的占位参数），断言 ``declared - set(实际 data)`` 为空。它只抓「声明了却没给」，抓不到「给了却没声明」 —— 后者会让
LLM 少看到有用的键，但不会让调用方读错。这条不对称关系写在 `SUBSET_CHECK_SCOPE` 里，免得下一个人以为它更强。负控（`test_negative_control_*`）—— 没有负控的门就是橡皮图章：
- 声明里塞一个实现不返回的键 ⇒ 第 2 条必须红；
- 把某个 `returns=` 换回不带引号的写法 ⇒ 第 1 条必须红；
- 把 `parse_declared_keys` 的 `unparseable` 折成 `parsed` + 空集
（这正是旧 `declared_keys` 的形态）⇒ 第 1 条必须红。最后一条负控是这个文件存在的理由：空集在下游是真空通过，「我没抽到键」与「它没有键」必须分开（三态纪律）。
"""

from __future__ import annotations

import hashlib
import json
import re
import tempfile
from dataclasses import replace
from pathlib import Path

import pytest

from agentflow import schema as S
from agentflow import manuscripts as MS

#: 手稿号由 `manuscripts.write` 按当前宽度分配（`schema.format_id`）——
#: 探针参数与夹具断言都从这里取，不写死宽度。
MS_ROW_ID = S.format_id(0)

#: 夹具里 `attack.create_plan` 真分配出来的计划号（探针表据此取参数）。
#: 为什么要有这一格：计划号是发号器给的（宽度随 `schema.ID_DIGITS`），
#: 探针参数写死四位会让 `attack.status` 落到"查不到"那一支，声明与实返于是对不上。
_ALLOCATED: dict[str, str] = {}
from agentflow.conductor import calling_as
from agentflow.store import Store
from agentflow.tools import ROLES, build_registry
from agentflow.tools import ocr_tools as OT
from agentflow.tools import search_tools as ST
from agentflow.tools.base import ToolRegistry, ToolSpec

from conftest import (add_concept, add_literature, add_relation, add_request, entry_name,
                      land_entry, lit_availability, write_library_file)
from test_tools_audit_fixes import declared_keys, parse_declared_keys

#: 共享判据所在的模块。判据的「判据」必须走模块属性取函数（不能只捕获 import 进来的
#: 那个名字）：负控要能把 `parse_declared_keys` 打成两态，而只有走模块属性才打得到
#: —— 打不到的话，那条负控就变成了在同义反复里自证。
import test_tools_audit_fixes as shared_declaration
# 论文正文 + 假 LaTeX 引擎的造法只留一份：`tests/paperfixture.py`。
# 旧路那个 `test_paperbuild._make_project` 随 `paper_package` 整条退场
# （业主 2026-10-13 裁定，退场面见 `draft/117`）—— 两份造法必然漂移，
# 所以这一格与 `tests/test_papercompile.py` 共用同一个夹具模块。
import paperfixture as FX
from agentflow import papercompile as PC

TS = "2026-01-01T00:00:00+00:00"

#: 名册规模。写死是刻意的：新增/删除工具时这条断言会红，而不是让新工具
#: 悄悄从这份门下面溜过去（「少测了几个」与「都测过了」必须能分开）。
#: 2026-10-13 随 `paper_package` 退场（`draft/117`）从 83 改成 79：
#: 四条旧工具（`paper_render` / `paper_build` / `paper_anchor` / `paper_state`）
#: 一起下线，编译那一格由既有的 `doc.paper_compile` 接手。
#: 2026-10-18：84 → 86（业主裁定给只读角色开产出登记通道：
#: `analysis.register_report`（C→`analysis_reports`）、`review.record_finding`（H→`review_findings`））。
#: 2026-10-20：86 → 93（业主口径：待新增文献列表 —— `lit.overlap_check` /
#: `lit.stage_add` / `lit.stage_list` / `lit.stage_withdraw` / `lit.stage_reject` /
#: `lit.admit` / `lit.admit_all` 七件）。
#: 2026-10-19 业主裁定「父子天然双向」：93 → 94
#: （`conductor.escalate` —— 子代理把卡住的那件事写进父的收件箱）。
#: 2026-10-22：94 → 95（业主逐字「G加动作」—— `doc.write_mapping` 是论文对应表唯一的写口）。
#: 2026-10-23：95 → 97（147 收口第 6 步：L 的形式化入口三件 —— `formal.formalize` /
#: `formal.check_formal` / `formal.record` 进册；同一批里 `verify.check_formal` 整条删除，
#: 于是净增 2 = 95 + 3 − 1）。
#: 2026-10-24：97 → 100（业主裁定「普通代理能追一层，M能想追几层追几层」：
#: `trace.children` 一层、`conductor.watch` 全树、`conductor.guide` 沿树指导三件）。
#: 2026-10-24 晚（D-53 业主裁定「把时钟做成系统原生工具」）：100 → 105
#: （`clock.now` / `clock.timer_start` / `clock.alarm_start` / `clock.timer_list` /
#: `clock.timer_cancel` 五件；顶层时钟在 `src/agentflow/clock.py`）。
#: 2026-10-26（D-59 业主裁定「销号的发起在父代理，销号的实际动作在秘书侧」）：105 → 106
#: （`conductor.retire_child` —— 父代理侧唯一的销号发起入口，落实仍在 `Secretary.retire`）。
#: 2026-10-26（D-68 业主裁定「就做手，不兜底」）：106 → 107
#: （`conductor.ack` —— 收件人自己把名下已读/已办的板项确认掉；销号门与 final 门都读它）。
#:
#: 这一格曾经写着"95 → 98"并附一句"`verify.check_formal` 的角色面收成空，但它仍在册，
#: 所以总数只加不减"—— 那句话在盘上已经不成立：那个工具不是"收成空角色"，
#: 是被整条删除（依据：`src/agentflow/tools/verify_tools.py` 顶部那段"工具
#: `verify.check_formal` 整条删除（不是把 `roles` 收成 `()`）"，以及
#: `python -m agentflow.cli tools` 的实测总数）。98 与 97 并存的含糊正是这次订正的理由。
#:
#: 两个口径（同一个包的两次装配，差的是 Lean 开关，不许互换）：
#:   · Lean 开：本常量与下面的 `registry` 都在这一档里跑 —— 件数就是 `TOOL_COUNT` 那个数
#:     （2026-11-03 现读 123；判据进程里 `tests/conftest.py` 把 `AGENTFLOW_LEAN_ENABLED`
#:     钉成 "1"，`formal_tools` 装在册）。
#:   · Lean 关：比 Lean 开那一档少 `formal.*` 三件 —— shell 缺省时 `formal_tools` 整个模块
#:     不装（那三件一件都没有）。这一档不写具体件数：写了就又是一颗会过期的数，
#:     需要时现算（`len(build_registry(...).registry.names())`）。
#: 两档都真的存在，且差的是哪三件也写在这里：把 Lean 关那一档的数搬进本常量会少算三件，
#: 而少算三件时这条判据"照样绿"—— 那正是最坏的一种绿。
#:
#: 2026-10-27：107 → 110（D-53 晚班时钟八件的收口）。`clock.periodic_start` /
#: `clock.periodic_stop` / `clock.timer_purpose` 三件进册，八件对全部角色都发。
#: 它们连同旧的五件一起改了 `returns=`（读数的格变多了：挂机 park_* / 等待账 /
#: 周期性巡查那几格），所以本文件的探针参数、键名来源表与破坏序也跟着补齐。
#: 2026-10-27 第二批：110 → 111（`clock.wait_any` —— 业主第三条裁定的后半个动作
#: 「可启动计时器等待任意计时器返回」）。它只写 `out/clock/wait_any.json` 这份意图账，
#: 登记在 `tools.UNIVERSAL_TOOLS`（写集空），所以只读角色也拿得到。
#: 2026-10-26 收货（G1）：112 → 114（`program.list` / `program.stop` —— 业主
#: 「重点完善子代理杀自己发出去的程序进程的工具……以及注销前检测的能力」）。两件单独
#: 成组、不并进 `clock.`：`clock.*` 恰好九件那条判据（`CLOCK_NINE`）原样成立，
#: 而 `program.stop` 是写工具、只读角色按副作用本来就该拿不到它。
#: 2026-10-27（L1 巡查三件）：114 → 117（`conductor.patrol` / `conductor.review_child`
#: / `conductor.patrol_verdict` —— 业主「给M设计自动审阅工具……M要做的只是根据这些
#: 信息对逐个活跃子代理给出"过"、指导意见」）。三件都在编排面（`roles=("M",)`），
#: 声明与实跑键集的判据见本文件那几条；行为判据在
#: `tests/test_m_patrol_reads_every_active_child.py`。
#: 2026-10-28：118 → 119（`conductor.void_items` —— D-08 那个死锁的出口：只许把
#: 「收件人已静默/退役」的 ack-only 通知作废，不许作废要交付的活）。
#: 2026-10-27（R-BE4 D1 Phase A）：117 → 118（`conjecture.register_conjecture` —— D 的
#: 主力动作此前只被 `capabilities` 读到、`build_registry` 从不装配，业主批准后进
#: `tools._MODULES`）。它的探针在 `_PREREQS` 里先落一条同样的 statement，于是自己这一趟
#: 走"命中既有行"那一支（`duplicate` / `duplicate_of` 两格都在）。
#: 2026-10-28（阶段 ③ 2B）：119 → 120（`search.retry_pending` —— 把「有元数据、
#: 没全文」的文献逐条再取一次；四结局 got / failed / no_location / cooled_down）。
#: 探针靠 `_PREREQS` 里那条 `table.create` 先落一行待取文献，于是主路径被真跑到。
#: 2026-10-30：120 → 121（`review.scan_text_integrity` —— 业主逐字「需要保证后续写
#: 论文不出现异常字符，给 H 加个工具审」）。它的探针扫的是 `registry` 夹具里现造的
#: `out/integrity-probe.tex`（一行干净英文 + 一个零宽空格）：主路径被真跑到，
#: `findings[]` 那七个键与 `detail[]` 那六个键因此都能观察到；`counts` 留一个非零
#: （`zero_width=1`）—— 六档全零的那一支由 `tests/test_h_can_audit_text_integrity.py`
#: 的 g2 钉着，两条判据分工不同（这一条问"实现到底给不给这些键"）。
#: 2026-11-04：123 → 124（`doc.mapping_cells` —— 业主逐字「如果数据位置都知道，要给 G
#: 开发辅助工具直接拿到」：G 按命题号直接取对应表那一行该填的每一格，只读）。
#: 2026-11-10：124 → 126（`draft/181` 的 A + B 批：C 的关系推断由"手算多跳"改成
#: "选根 → 按层展开局部树 → 对 frontier 拼接"—— `ledger.resolve`（选根，候选节点）
#: 与 `ledger.expand`（`depth` 必填的局部树）两件只读工具。它们的探针真跑到了
#: `ok=True` 那一支（前置在 `_PREREQS` 里铺一条命题 9001 与两条依赖边 ⇒ 树里有
#: 节点 / 边 / frontier 三样），所以键名读自实跑观测。
#: 2026-11-11：126 → 127（`manuscripts.submission_reading` —— `4f875733` 把此前
#: src 零调用点的 `manuscriptsubmission.submission_reading` 暴露成只读工具，全部
#: 可召唤角色一件；探针走 `_PREREQS` 里铺的那份证明稿，读到提交状态那几个键）。
#: 2026-11-16：127 → 127（`conductor.broadcast` 整件退场，业主逐字「广播工具…全面退场」；
#: 工具体与 `returns=` 一起退出 ⇒ 本表、观测集合与 `MUTATING_LAST` 同步删掉它）。
#: 2026-11-28：127 → 128（`verify.cited_surface` —— 审计 `temp/audit-ghv/REPORT.md` §2.3
#: 的 ② 落地方案 B：V 的被引面只读口，`roles=("V",)`；探针走 `_seed()` 里那两份
#: 证明手稿（一份有依赖段、一份没有 ⇒ 两条返回路径的键集合都见过一次实跑）。
#: 2026-11-28：128 → 127（`review.scan_text_integrity` 摘件 —— 审计 `temp/audit-ghv`
#: §6 第 5 条：六类字符就在 `review.scan` 的 `kinds=["text_integrity"]` 里，同一份实现，
#: 教法从 2026-11-01 起就是"机械读数走一个入口"）。它的探针与观测集合一并删掉；
#: 六类判据仍在 `tests/test_h_can_audit_text_integrity.py`（改走统一入口，断言一句没松）。
TOOL_COUNT = 130

#: 本轮允许被跳过的工具数上限（依据见 `test_..._subset_...` 的 docstring）。
MAX_SKIPPED = 0

#: 判据的范围（写在常量里，免得它被当成比实际更强的东西）：
SUBSET_CHECK_SCOPE = (
    "**这一条**只抓『声明了却没给』（declared - actual 非空，键在**任意嵌套层**取并集）；"
    "它抓不到『给了却没声明』—— 那一条由**同文件的另一条判据**盖住，见下。"
    "它也不检查数组里逐元素的一致性：同一个数组的多个元素被并成一份键集合，"
    "所以『元素 A 有、元素 B 没有』这种漂移**这一条**抓不到。"
    "⚠️ 2026-10-15 起，那两个盲区**各有一条判据**了（三条各管一件事，别把强度混起来）：\n"
    "  ① 『给了却没声明』：`test_no_tool_returns_a_top_level_key_it_does_not_declare`"
    "（只看顶层键；反真空 `DECLARED_COVERAGE_MIN`；实测全部工具零缺键）。"
    "为什么它值得单独一条：`tools/base.py:721` 把 `returns` 拼进 function-calling 的 "
    "`description` ⇒ **模型看得到**，于是「声明里没有」= 「模型不知道这个字段存在」"
    "（`doc.scan_claim` 的 `status_axis`/`undecided_reason` 就是这一类 —— 那两格**正是三态**）；\n"
    "  ② 『数组里逐元素不一致』：`test_every_element_of_an_array_carries_the_same_top_level_keys`"
    "（实测全部工具里只有 `table.schema` 犯过，132 处，已修）。"
)

# ---------------------------------------------------------------- 豁免清单
#
# 豁免必须是写下来的、可审阅的，不是「抽不到就跳过」。
# 每一条都要回答同一个问题：为什么这个工具没有键集合？
#
# 判据（写死，不接受「我抽不出来」这个理由）：
#   data 是标量（bool/int/str），或「形状由别处决定的行对象」
#   ⇒ 这个工具自己没有键集合可声明。
# 绝不允许的豁免理由：「正则抽不到」「写起来麻烦」「暂时先放行」。
NO_KEY_SET_EXEMPTIONS: dict[str, str] = {
    "fs.read": (
        "data 是**字符串标量**（文件正文）；键集合只存在于 meta"
        "（encoding/bytes_read/total_bytes/truncated/had_errors/sha256），而 meta 不是 data。"
    ),
    "fs.delete": "data 是**布尔标量**（是否真的删掉了）；found 在 meta 里 —— 布尔没有键。",
    "table.count": (
        "data 是**整数标量**（行数）。它的契约是『计数不受 limit 影响』"
        "（见 `table_tools.table_count` 的 docstring），不是『返回哪些键』。"
    ),
    "table.create": "data 是**新主键字符串**（标量）；落盘整行在 meta.row 里，不是 data。",
    "table.update": "data 是**主键字符串**（标量）；合并后的整行在 meta.row 里，不是 data。",
    "table.delete": "data 是**布尔标量**（是否真的删掉了）；引用者清单在 meta.references 里，不是 data。",
    "table.get": (
        "data 是**行对象或 None** —— 行对象的字段由**那张表的 schema** 决定"
        "（statements 与 literature 的字段完全不同），本工具不承诺固定键集合；"
        "『有没有』由 meta.found 表达。"
    ),
}

# ---------------------------------------------------------------- 探针参数
#
# 每个工具一次调用，参数取「类型正确的最小占位值」。它们不是测试数据，
# 而是「让工具走到它的 ok 分支」的最小输入。
#
#: proof 级断言的落点（`D-1` 的写入期判据要求它真的存在）。`_seed` 会写出这个文件。
#: 定义必须在 `CLAIM` 之前：`CLAIM` 里要用它（模块级常量，顺序即依赖）。
PROOF_REL = "proofs/fixture.lean"

#: `verify.cited_surface` 的探针靶子（2026-11-28）：一份带 `## 依赖` 段的证明手稿。
#: `_seed` 会写出它。为什么要真一份：那一件的 `returns=` 声明了 `surface[]` 里的五个
#: 嵌套键（stmt_id / label / statement_text / grade / dep_quote）—— 被引面为空时它们
#: 一个都观察不到，声明与实跑就无法对账（与 `review_findings` 那段注释同一条理由）。
CITED_PROOF_REL = "manuscripts/F/f-proof-000900.md"
#
# `evidence_kind="proof"` 的断言在 `D-1` 之后还要满足写入期判据：必须引一条
# proof 级实验、并且给出一个盘上真的存在的 `proof_location`。所以这条夹具
# 引 `exp:0000`（`_seed` 已经把那一行造成 formal/proof），落点用 `PROOF_REL`
# （`_seed` 会真的在工作区里写出那个文件）。
# 这不是"为了让判据变绿而造数据"：判据要问的正是"实现到底给不给这些键"，
# 而一条走不到 ok 分支的探针压根没回答这个问题（与 `_seed` 里那段注释同一条理由）。
CLAIM: dict = {
    "claim_id": "claim-1",
    "section": "主要结果",
    "text": "谱落在区间内。",
    "evidence_kind": "proof",
    "citations": ["exp:0000", "lit:0000"],
    "is_negative": False,
    "negation_kind": None,
    "disclaimer": "",
    #: proof 级断言的可复核落点（`D-1`）：`_seed` 会真的把它写进工作区。
    "proof_location": PROOF_REL,
}

BUDGET: dict = {"max_rounds": 4, "max_parallel_subgoals": 2, "max_persist_attempts": 2, "max_depth": 2}

#: `doc.paper_compile` 的探针项目根。夹具在临时工作区里现造：用 `paperfixture`
#: 把正文写进 `<根>/out/package/main.tex`、再装一个会写出 `main.pdf` 的假 LaTeX 引擎
#: （默认那一条走的是"编成了"那一支，声明里的键集合就是它给的）。
PAPER_PROJECT = "projects/p2"
#: 工作区内的样例正文（fs.* / ocr.* / trace.literature / verify.* 都读它）。
SOURCE_TEXT = "An abelian group is a group in which the commutative law holds.\n"
#: 落点名由正文现算（B2a 唯一形态）；`fs.*` 读的是工作区相对路径，所以前面带 `library/`。
FLAT_SOURCE = entry_name("source.txt", SOURCE_TEXT)
SOURCE_REL = f"library/{FLAT_SOURCE}"

#: `doc.write_mapping` 的探针正文：正文里必须真有一个定理类环境，表里那一行才有对应物
#: （`papermapping` 双向查孤儿：正文有表里没有、表里有正文没有都算问题）。
#: 这里用实验类环境，对应 `_seed` 已经铺好的 `exp:0000` 那一行 ⇒ 行的三条轴
#: （台账代号码 / 证明号 / 文件）都能真的走通，而不是靠"没有可对的东西"蒙过去。
MAPPING_TEX = (
    "\\documentclass{article}\n"
    "\\begin{document}\n"
    "\\begin{experiment}\\label{exp:fixture}\n"
    "The probe enumerates the first 64 periods.\n"
    "\\end{experiment}\n"
    "\\end{document}\n"
)
#: 表里那一行指向的包内相对路径（`papermapping` 按包根 `<项目根>/out/package` 解析它；
#: 缺了会判 `mapping_file_missing`）。
MAPPING_ROW_FILE = "proofs/experiment.md"

#: `ocr.run` 的输入：它只收 PDF 与图片（`.txt` 会以 `kind=unsupported_format` 失败 ——
#: 那是实现的有意设计，不是缺陷）。所以这里造一张真的 8x8 PNG。
#:
#: 2026-11-22（STRICT-READ-PATHS）：`ocr.*` 的相对路径只按唯一真身
#: `store.library_path`（`library/` 基准）解析 —— 所以 `_seed` 写的落点仍是"工作区里
#: 哪一份文件"（`OCR_IMAGE_REL`，带 `library/` 前缀），而工具参数给的是"`library/` 下的
#: 相对名"（`OCR_IMAGE_NAME`）。带前缀的写法是旧形态，工具面会受控拒它。
OCR_IMAGE_REL = "library/scan.png"
#: 传给 `ocr.run` 的那个相对名（`library/` 基准）。
OCR_IMAGE_NAME = "scan.png"

#: 给 `verify.run_experiment` 用的探针脚本（与 `tests/test_agent_e.py::HONEST_PROBE` 同形：
#: 只报告观察结果，不声称证据等级之外的东西）。
HONEST_PROBE = """
import json
print("REPRO_RESULT: " + json.dumps({
    "result": "supports",
    "evidence_kind": "cross_check",
    "observations": {"grid": 64, "max_err": 1e-9},
    "counterexample": None,
    "negation_kind": "not_proved",
}))
"""


def _doc_row() -> dict:
    """一份合法稿件行（`review.scan_document` 的 doc 参数）。"""
    return S.Document(
        doc_id="0000",
        kind="paper",
        title="稿件",
        markdown_path=None,
        claims=[dict(CLAIM)],
        status="draft",
        review_rounds=0,
        created_at=TS,
        updated_at=TS,
    ).to_dict()


#: 有些工具的判据要求先跑另一个工具（`fs.edit` 的"读后写"闸：业主 2026-10-10 裁定 9甲，
#: DSH `dsh-fs-observation-policy` 的搬运）。探针照真实循环同一条纪律：先读、再改。
#:
#: `conjecture.register_conjecture`（2026-10-27，「D 的主力动作」进装配面那一批）也要一格前置：
#: 它的 `returns=` 声明的 `duplicate_of` 只在判重支出现（D13：没给 `conjecture_id` 时先按
#: 规范化 `statement` 判重，命中才写这一格）⇒ 探针必须先落一条同样的 statement，自己这一趟才是
#: "命中既有行"那一支。前置就是同一件工具的同一条参数（与 `fs.edit` 同一条纪律：真实循环里
#: 「重试即命中」本来就长这样）。
_CONJECTURE_PROBE: dict = {
    "statement": "探针：有限群的阶数等于各素因子幂的乘积",
    "origin": "doc:0000#probe",
    # `status` 缺省是 proposed，而 `schema.Conjecture.validate` 逐字要求"proposed 必须给
    # testable（给不出就落 needs_evidence）"⇒ 三个键都给（形状见工具的参数说明）。
    "testable": {"parameters": "有限群的阶 n 与它的素因子分解",
                 "criterion": "阶等于各素因子幂的乘积（Sylow 计数可判）",
                 "falsified_by": "找到一个阶不等于各素因子幂乘积的有限群"},
}
#: `search.retry_pending` 探针的前置行：有元数据、有定位、没有全文。
#: 地址用 `example.invalid`（RFC 2606 保留域）—— 就算哪天夹具忘了给下载器打桩，
#: 这一条也打不到真实主机。
_PENDING_LITERATURE: dict = {
    "title": "探针：只有元数据没有全文的文献",
    "type": "J",
    "summary": "判据探针用：这一行的地址永远取不到字节",
    # 2026-11-21 DGWIDE ③：`table.create(table="literature")` 造行也按用户声明核。
    # 这一行只服务 `search.retry_pending` 的"没全文"分支 ⇒ 路径取一份不存在的
    # 文件（声明已把 `books_probe/` 整目录点名），行为与改前 `path=None` 同档。
    "path": "books_probe/missing-retry.pdf",
    "processed": False,
    "download": {"status": "skipped", "error": "no_local_path",
                 "url": "https://example.invalid/probe-retry.pdf"},
}

def _seed_a_proof_statement(registry: "ToolRegistry") -> None:
    """给 `doc.write_mapping` 的探针铺一条带证明正文的命题（成文门的前置）。

    为什么不加进 `_seed`：`formal.record` / `verify.*` 那一族探针靠"没有可绑的命题行"
    落到受控拒绝那一支（见 `CODE_ONLY_KEY_SOURCE` 的注释），全局加一例会改掉它们的读数。
    也不走 `table.create`：`statements` 不由通用写口直写（`store.direct_write_refusal`）。
    """
    from agentflow import schema as S

    store = registry.probe_store
    stmt = S.Statement(
        stmt_id="9001", origin="own_result", kind="theorem", label="Theorem 0.1 (probe)",
        statement_text="探针命题（短版）", statement_full="探针命题：若假设成立则结论成立。",
        proof_text="Proof. 由定义直接得到。",
        # `None` 要配一句理由（`Statement.validate`：没校验要说清为什么还没校验）
        quote_verified=None, quote_reason="还没校验：探针没有可比全文",
        evidence_kind="heuristic", status="active", created_at=S.now_iso())
    stmt.validate()
    with store.tx("statements", actor="probe", note="doc.write_mapping 探针的前置") as tx:
        tx.upsert("statements", stmt.to_dict(), note="doc.write_mapping probe")


def _seed_proof_manuscripts_table_probe(registry: "ToolRegistry") -> None:
    """`doc.proof_manuscripts_table` 的前置：先让 `doc.write_mapping` 落 `MAPPING.json`。

    为什么必须铺：这张表从 `statements` 台账 + `MAPPING.json` 现读现渲染；读不到那两样
    就是 `unreadable`（一个字节不写）。判据要求探针打在成功支上，所以先按同一份论文夹具
    落一次对应表。`doc.write_mapping` 自己也要 `_seed_a_proof_statement` 那条命题。
    """
    _seed_a_proof_statement(registry)
    res = registry.call("doc.write_mapping", project=PAPER_PROJECT, rows=[{
        "kind": "experiment",
        "label": "exp:fixture",
        "env_no": 1,
        "ledger_id": "exp:0000",
        "proof_no": 1,
        "file": MAPPING_ROW_FILE,
        "citation_loc_reason": "探针实验，没有外部引文位置",
    }])
    assert res.ok, res.error


#: `doc.mapping_cells` 探针的现场根（业主 2026-11-04 新加的那件只读工具）。
#:
#: 为什么不复用 `PAPER_PROJECT`（`projects/p2`）：那是 `doc.write_mapping` / `doc.paper_compile`
#: 的现场，正文里只有 `exp:fixture` 那一个实验环境；`mapping_cells` 要的是「对应表里有这一行、
#: 正文里也有那个环境」的一对。往 `p2` 里加一个定理环境会让 `doc.write_mapping` 的探针多出
#: 一条"正文有、表里没有"的孤儿（`_orphan_problems`）⇒ 两条判据互相拆台。所以另起一个项目根。
MAPPING_CELLS_PROJECT = "projects/cells"

#: `MAPPING_CELLS_PROJECT` 的正文：一个定理环境，label 与探针行那一格逐字相同。
MAPPING_CELLS_TEX = (
    "\\documentclass{article}\n"
    "\\begin{document}\n"
    "\\begin{theorem}\\label{thm:probe}\n"
    "The probe theorem.\n"
    "\\end{theorem}\n"
    "\\end{document}\n"
)


def _seed_mapping_cells_probe(registry: "ToolRegistry") -> None:
    """给 `doc.mapping_cells` 铺一个「理论行、九格都取得到」的最小现场。

    为什么不是"让它落在受控拒绝那一支"：`MAX_SKIPPED = 0` 要求每个工具都走到 ok 分支，
    而 `doc.mapping_cells` 的 `data` 只在 `ok=True` 时才是那个六键字典。所以现场必须
    自洽：一条在册命题（理论行 —— 证明栏不是程序 ⇒ 通道为空、凭据两格按"不适用"填空串）、
    一张表里真有一行指到它、正文里真有那个定理环境。三样都齐，`papermapping.mapping_cells`
    才判 `ok=True`（判据原话在 `tests/test_doc_mapping_cells_tool.py`，这里不重判一次）。
    """
    import json

    from agentflow import papermapping as PM

    # 命题 `9001` 由共用的 `_seed_a_proof_statement` 落（`doc.write_mapping` 的前置也用它）。
    _seed_a_proof_statement(registry)
    root = Path(registry.probe_store.root)
    project = root / MAPPING_CELLS_PROJECT
    package = PM.package_dir(project)
    package.mkdir(parents=True, exist_ok=True)
    (package / "main.tex").write_text(MAPPING_CELLS_TEX, encoding="utf-8", newline="")
    rows = [{
        "kind": "theorem", "label": "thm:probe", "env_no": 1,
        "ledger_id": "stmt:9001", "proof_no": 1, "file": "main.tex",
        "citation_loc_reason": "探针：我方自产命题，没有外部引文",
    }]
    (package / PM.MAPPING_JSON_NAME).write_text(
        json.dumps({"rows": rows}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8", newline="")


def _seed_readable_evidence(registry: "ToolRegistry") -> None:
    """`lit.admit` 探针的前置：给 000000 / 000004 两槽铺"读过正文"的证据。

    为什么是前置而不是 `_seed`：装配注册表时 `fs_tools.register` 会清空
    `fs_observation` 的观察台账，`_seed` 里写下的 `fs.read` 观察活不到探针那一趟；
    前置在 `calling_as(...)` 里、装配之后执行，owner 与探针那一趟相同。
    证据形态由 `conftest.lit_availability` 一处给（与真机 `text.extract` → `fs.read`
    同形，正文须比摘要多 ≥500 字）。
    """
    lit_availability(registry.probe_store, "r-000001", ["000000", "000004"], "readable")


#: 前置的两档：`(工具名, 参数)` = 先跑那次工具调用；直接给一个可调用 = 铺数据（不走工具）。
_PREREQS: dict[str, Any] = {
    "fs.edit": ("fs.read", {"path": "out/edit-target.txt"}),
    # `lit.admit`：两槽的"读过正文"证据必须在注册表装配之后、`calling_as` 里铺
    # （`fs_tools.register` 会清观察台账）；理由见 `_seed_readable_evidence` 与
    # `_seed` 里 2026-11-20 那段注释。
    "lit.admit": _seed_readable_evidence,
    # 批量重取（2026-10-28，阶段 ③ 2B）：先真落一行「有元数据、有下载地址、没全文」的
    # literature —— 没有它，这一趟的 `rows[]` 会是空的，而 `rows[]` 的十二个键就
    # 全成了"声明了却没给"的假红（探针必须打在主路径上，见本文件 docstring 的
    # 「观测必须打在声明所描述的那一支上」）。
    # 为什么用 `table.create` 而不是改 `_seed`：`_seed` 是每个工具的公共夹具，
    # 往里加一条没全文的 literature 会改掉所有读那张表的探针（`search.local` /
    # `trace.literature` / `table.count` …）的读数。
    "search.retry_pending": ("table.create", {
        "table": "literature",
        "row": _PENDING_LITERATURE,
    }),
    # 成文门（2026-10-28，业主口径「G 只能用研究产出」）：`doc.write_mapping` 现在要求
    # 台账里有可依赖的研究成果（`proof_text` 非空或 `quote_verified=true`）才许写表。
    # 夹具原来没有这样的命题行 ⇒ 门会正确地拒掉它，而这条判据问的是"声明 ⊆ 实跑"
    # ⇒ 前置必须补上（见 `_seed_a_proof_statement` 的 docstring：为什么不加进 `_seed`）。
    "doc.write_mapping": _seed_a_proof_statement,
    # 附录「Proof manuscripts」三列表（2026-12-02）：先落一次对应表（MAPPING.json 是它的
    # 两个输入之一），否则探针只会走到 `unreadable`（没查成，不是一致）。
    "doc.proof_manuscripts_table": _seed_proof_manuscripts_table_probe,
    # 对应表逐格取数（2026-11-04，业主「如果数据位置都知道，要给 G 开发辅助工具直接拿到」）：
    # 现场见 `_seed_mapping_cells_probe`（另起一个项目根，不往 `p2` 里加定理环境）。
    "doc.mapping_cells": _seed_mapping_cells_probe,
    # 局部树两件（2026-11-10，`draft/181` 的 A + B 批）：`ledger.expand` 的树要有
    # 节点 / 边 / frontier 三样才验得全声明键 ⇒ 先铺一条命题 9001（`_seed_a_proof_statement`
    # 已经落过它，幂等）与两条依赖边：9001 向上依赖文献 0000（外部根）、9002 向下引用 9001，
    # 而 9003 又引用 9002（于是 depth=1 时 9002 落在 frontier 上）。
    "ledger.resolve": lambda reg: _seed_ledger_probe(reg),
    "ledger.expand": lambda reg: _seed_ledger_probe(reg),
}


def _write_integrity_probe(root: Path) -> None:
    """造 `review.scan(kinds=["text_integrity"])` 的探针目标：一行干净英文 + 一个零宽空格。

    为什么必须现造而不是扫 `_seed` 里那些文件：探针要打在声明所描述的那一支上
    （见本文件 docstring 的「观测必须打在声明所描述的那一支上」）。六档全零那一支
    由 `tests/test_h_can_audit_text_integrity.py` 的 g2 钉着，这一条要的是
    「读成了、有发现」那一支 —— 否则 `findings[]` 那七个键与 `detail[].counts`
    都观察不到，「声明 ⊆ 实跑」在那几格上会退化成空集比较（`G-21`）。
    """
    target = root / "out" / "integrity-probe.tex"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("A clean English sentence.\nzero\u200bwidth here.\n",
                      encoding="utf-8", newline="")


def _seed_ledger_probe(registry: "ToolRegistry") -> None:
    """给 `ledger.*` 两件的探针铺一棵最小局部树（命题 9001 ← 9002 ← 9003）。

    为什么要铺：`ledger.expand` 的返回里，`edges[]` / `frontier[]` / 依赖面那几组的
    嵌套键只在"树里真有边、边界上真还有下一层"时才会出现；空树会让那些声明键
    全部观察不到，判据退化成空集比较（`G-21`）。三条边刚好让 depth=1 的树有：
    一个外部根（文献 0000）、一个子节点（9002）、一个边界节点（9002 还能向下看 9003）。
    """
    _seed_a_proof_statement(registry)          # 命题 9001（幂等：doc.write_mapping 也用它）
    store = registry.probe_store
    extra = [
        S.Statement(stmt_id="9002", origin="own_result", kind="lemma",
                    label="Lemma 0.2 (probe)", statement_text="探针命题二",
                    statement_full="探针命题二：由 9001 直接得到。",
                    proof_text="Proof. 由 9001 得到。", quote_verified=None,
                    quote_reason="还没校验：探针没有可比全文",
                    status="active", created_at=S.now_iso()),
        S.Statement(stmt_id="9003", origin="own_result", kind="theorem",
                    label="Theorem 0.3 (probe)", statement_text="探针命题三",
                    statement_full="探针命题三：由 9002 直接得到。",
                    proof_text="Proof. 由 9002 得到。", quote_verified=None,
                    quote_reason="还没校验：探针没有可比全文",
                    status="active", created_at=S.now_iso()),
    ]
    with store.tx("statements", actor="probe", note="ledger 探针的前置") as tx:
        for row in extra:
            row.validate()
            tx.upsert("statements", row.to_dict(), note="ledger probe")
    deps = [
        S.Dependency(dep_id="990001", used_by="stmt:9001", kind="theorem",
                     label="探针：依赖文献 0000", status="closed",
                     source_lit_id="0000", path_group=1,
                     created_at=S.now_iso(), created_by="probe"),
        S.Dependency(dep_id="990002", used_by="stmt:9002", kind="theorem",
                     label="探针：9002 依赖 9001", status="closed",
                     source_stmt_id="9001", path_group=1,
                     created_at=S.now_iso(), created_by="probe"),
        S.Dependency(dep_id="990003", used_by="stmt:9003", kind="theorem",
                     label="探针：9003 依赖 9002", status="closed",
                     source_stmt_id="9002", path_group=1,
                     created_at=S.now_iso(), created_by="probe"),
    ]
    with store.tx("dependencies", actor="probe", note="ledger 探针的前置") as tx:
        for dep in deps:
            dep.validate()
            tx.upsert("dependencies", dep.to_dict(), note="ledger probe")


def tool_params() -> dict[str, dict]:
    """全部工具各自那一次调用的参数。"""
    plan_id = _ALLOCATED.get("plan_id") or "0000"
    probe_root = _ALLOCATED.get("probe_task_root") or ""
    probe_child = _ALLOCATED.get("probe_task_child") or ""
    return {
        # 局部树两件（2026-11-10，`draft/181` 的 A + B 批）：探针都打在成功支上。
        # `resolve` 按号命中 9001（前置由 `_PREREQS` 铺好）；`expand` 从 9001 起
        # depth=1 双向展开（树里有节点 / 边 / frontier，声明键因此都观察得到）。
        "ledger.resolve": {"query": "9001"},
        "ledger.expand": {"node": "stmt:9001", "depth": 1},
        # 2026-10-29（wake_blocked）：探针走默认那一支（dry_run=True、approve 空）——
        # 它必须 ok=True 且给全 returns 的键（"没批准"是受控拒绝，不是异常）。
        "conductor.wake_blocked": {"dry_run": True},
        # ---- 只读角色的两件产出登记工具（2026-10-18 业主裁定；判据 `test_readonly_output_channel`）----
        # 参数取最小合规形态：C 交一份报告、H 记一条自己读出来的发现。
        "analysis.register_report": {
            "kind": "gaps",
            "summary": "探针：登记一份最小报告",
            "markdown": "# 探针\n\n这是一份用于判据的最小分析报告。\n",
        },
        # 2026-11-27（CEDT-OWN）：改自己交过的那一份报告。靶子由 `registry` 夹具
        # 在 `tool_params()` 取值之前造好并把号写进 `_ALLOCATED` ⇒ 这一枪打在主路径
        # （`edited=True`），`returns` 里的每一格都观察得到。
        "analysis.edit_report": {
            "report_id": _ALLOCATED.get("edit_report_id") or "000000",
            "reason": "探针：payload.probe 与判据读数矛盾（before → after）",
            "summary": "探针：改后的一句话结论",
            "payload": {"probe": "after"},
        },
        "review.record_finding": {
            # 夹具里唯一那份稿件是 `0000`（与 `review.review_document` 同号）；
            # 不存在的稿号会被工具按校验拒绝（那属于『没查成』，判据不认）。
            "doc_id": "0000",
            "kind": "unsupported_claim",
            "target": "claim:000000",
            "message": "探针：这条断言没有给依据",
            "evidence": "判据探针用",
            "level": "warning",
        },
        # 文本完整性审计（2026-10-30）：扫 `registry` 夹具里现造的那一份
        # `out/integrity-probe.tex`（一行干净英文 + 一个零宽空格）。不传 `limit`：
        # 缺省那一支也要被走到（它是 `returns` 里唯一带默认值的参数）。
        # 统一入口（2026-11-01）：只验键集，扫的是同一份现造的探针正文。
        # kinds 给三类：既有实现（text_integrity）、纯模块的（cites）、以及台账那一类
        # （不给 project ⇒ 它如实报「没查成」，而三态纪律要求那条路也走一遍）。
        "review.scan": {
            "kinds": ["text_integrity", "cites", "ledger_match"],
            "paths": ["out/integrity-probe.tex"],
        },
        # 统一入口（2026-11-01）：只验键集，扫的是同一份现造的探针正文。
        # kinds 给三类：既有实现（text_integrity）、纯模块的（cites）、以及台账那一类
        # （不给 project ⇒ 它如实报「没查成」，而三态纪律要求那条路也走一遍）。
        "review.scan": {
            "kinds": ["text_integrity", "cites", "ledger_match"],
            "paths": ["out/integrity-probe.tex"],
        },
        # 2026-11-28：`review.scan_text_integrity` 摘件（六类就在上面这一件的 kinds 里），
        # 它的探针条目一并删掉 —— 留着会变成"探针里有已删的工具"。`out/integrity-probe.tex`
        # 仍由 `review.scan` 那一格用着（text_integrity 那一类真跑到零宽空格）。
        # ---- D-53 的时钟五件（2026-10-24 晚）----
        # 探针只验键集，不真的等到点：计时器给 1 小时、闹钟给 2099 年，
        # 两次调用都停在"pending"那一支（返回值键集合与成功投递那一支相同）。
        # `timer_cancel` 用不存在的号：它返回"查过了、没有这一条"（ok=True），
        # 不是工具失败 —— 三态纪律，见 `clock_timer_cancel` 的 docstring。
        "clock.now": {},
        "clock.timer_start": {"after_sec": 3600,
                              "reason": "探针：只验键集，不真的等到点"},
        "clock.alarm_start": {"at": "2099-01-01T00:00:00+00:00",
                              "reason": "探针：只验键集，不真的等到点"},
        "clock.timer_list": {},
        "clock.timer_cancel": {"timer_id": "tm-000000"},
        # ---- 时钟另外三件（2026-10-27 收口）：周期性巡查起/停 + 补目的 ----
        # 三件都走"受理了、还没到点"那一支：巡查给 1 小时一拍、等到被停，
        # 补目的给一个不存在的编号（`filled=false`，`state=not_found`）——
        # 都是成功读数（三态：查过了、没有这一条），不是工具失败。
        "clock.periodic_start": {"every_sec": 3600, "purpose": "探针：周期性巡查",
                                 "until_sec": 3600},
        # 停一条不存在的巡查：与 `clock.timer_cancel` 同一条三态纪律 —— 返回
        # "查过了、没有这一条"（ok=True，state=not_found），不是工具失败。
        "clock.periodic_stop": {"periodic_id": "pd-000000",
                                "reason": "探针：只验键集，不真的停巡查"},
        "clock.timer_purpose": {"entry_id": "tm-000000",
                                "purpose": "探针：只验键集，补一句目的"},
        # ---- 时钟第九件（2026-10-27 第二批）：等待任意计时器返回 ----
        # 探针走到 ok 分支：`observations` 的 `calling_as("t-probe", …)` 给了台账号，
        # 于是意图写得成；该台账号名下一条计时器都没有 ⇒ 读数是 `requested=true /
        # waiting=false / pending=[]`（三态里的"要求过等、而没有可等的东西"那一档，
        # 也正是"无事可做 ⇒ 交差"的判据输入）。键名读自实跑观测。
        "clock.wait_any": {"purpose": "探针：只验键集，等任意计时器返回"},
        # ---- 程序两件（G1，2026-10-26）----
        # `program.list` 的探针工作在"查成了、我名下没有程序在跑"那一支（夹具里没有
        # 起过任何程序）：`retire_ready=true`、`unowned=[]`，键集合与有程序那一支相同。
        "program.list": {},
        # `program.stop` 给一个不存在的编号 ⇒ `not_found`（ok=True 的受控读数，
        # 与 `clock.timer_cancel` 打不存在的号同一条三态纪律）。四档读数共用
        # `_program_stop_payload` 那一份形状 ⇒ 键集合在这里照样验得全；真跑到
        # killed / already_exited / not_mine / timeout 四档的判据在新文件
        # `tests/test_a_program_i_started_is_a_program_i_can_stop.py`。
        "program.stop": {"timer_id": "tm-000000"},
        # ---- 主控的编排面工具（T0-9）：探针参数一律用"不会真的派活出去"的形态 ——
        # 主控的 Conductor 默认没有角色接线，派活会以 refused/not_wired 如实落台账，
        # 而 `ok(...)` 照样返回（拒绝 ≠ 工具失败）。`ensure_project` 的落点由夹具注入临时目录。
        # 2026-10-16（口径 S2）：派活只要 `task`（`action` 那一格已从 schema 摘掉）。
        "conductor.summon": {"target_role": "E", "task": "列一遍实验",
                             "input_key": "probe"},
        # 批量派活：夹具里的 Conductor 没有角色接线 ⇒ 每一项都以 `refused/not_wired`
        # 落台账，而工具照样返回 ok 载荷（拒绝 ≠ 工具失败）。两个 target 用不同
        # `instance`，正是"同角色并发多实例"那条路（分波与峰值会出现在返回里）。
        "conductor.summon_many": {
            "targets": [
                {"target_role": "E", "task": "列一遍实验", "instance": "1"},
                {"target_role": "E", "task": "列一遍实验", "instance": "2"},
            ],
            "why": "探针：只验键集，不真的派活",
        },
        "conductor.ledger": {"view": "stats"},
        "conductor.stop": {},
        "conductor.resume_brief": {},
        "conductor.cancel": {},
        "conductor.ensure_project": {"project_name": "probe1", "start": "cold"},
        "conductor.state": {},
        # 工作项板（业主 2026-10-08 裁 A1=甲）：真跑一次，键集与 `returns=` 逐字比对。
        # 夹具工作区里板上是空的 ⇒ 走的是"读成了、板上没事"那一支（`checked=True, board_open_count=0`）。
        "conductor.board": {},
        "conductor.role_spec": {"role_name": "C"},
        "conductor.acceptance": {},
        # 收工门（`draft/37` §16 P3）：探针没给项目根 ⇒ 两格都是 unknown
        # （`paper` 落 `paper_not_checked`、`acceptance` 落 `acceptance_not_checked`）——
        # 而 unknown 不是失败：这条走的就是那个成功支，`can_close` 为假不算工具失败。
        # （旧那一格是 `anchor`，2026-10-13 随 `paper_package` 整条退场，见 `draft/117`。）
        "conductor.closing": {},
        "conductor.status_report": {"since": "2026-10-05", "out_dir": "out/report"},
        # 广播（S6-b）：2026-11-16 整件退场（业主逐字「广播工具…全面退场」）⇒
        # 它不再有 `returns=` 可验，本表与下面的观测集合都不再收录它。
        # 上行（业主 2026-10-19「父子天然双向」）：探针必须走到成功支（`state="escalated"`），
        # 因为受控拒绝那一档（`not_caller`）`data=None` ⇒ 键集合根本拿不到。
        # "我是谁 / 我的召唤者是谁 / 哪个会话"三件事都由 `observations` 夹具的
        # `calling_as` 提供（工具形状里没有这几格）—— 夹具因此给它挂了一个父。
        "conductor.escalate": {"need": "探针：取回 lit:0000 的全文",
                               "kind": "fetch_fulltext", "evidence": ["lit:0000"]},
        # 全树追踪（2026-10-24 业主裁定）：探针读 `_seed` 铺的那棵两节点树。
        # `calling_as` 给的是 M 的身份 ⇒ 层数不截断、也能读任意一支。
        "conductor.watch": {"task_id": probe_root, "window": 3},
        # 沿秘书链指导（2026-10-26 业主裁定「只走秘书链，逐级转发」）：探针身份
        # `t-probe` 不在 `tasks` 台账里 ⇒ 第一跳就拼不出链（受控拒绝 `no_identity`，
        # `status="unknown"`）。三档（delivered / refused / unknown）共用同一份
        # `data` 字面量 ⇒ 键集合在受控拒绝支上照样验得全；真跑到 delivered 与
        # `broken_chain` / `retired_target` 三支的判据在新文件
        # `tests/test_guide_goes_down_the_secretary_chain.py`。
        "conductor.guide": {"to": probe_child, "text": "探针：沿秘书链指导一条"},
        # 销号（D-59，2026-10-26）：探针「落在受控拒绝那一支」 —— 探针的身份是
        # `t-probe`（`observations` 的 `calling_as`），而 `probe_child` 的父是
        # `probe_task_root` ⇒ 工具回 `state=refused`（"不是你的子代理"）。这一支与
        # 成功支、unknown 支的 `data` 键集合是同一套（本工具的 `data` 是
        # `conductor_retire_child` 里那一个字面量字典，三档共用），所以这条探针照样
        # 能验"声明 ⊆ 实现"；真跑到三分支的判据在
        # `tests/test_a_parent_retires_its_finished_child.py` 的 ①②③④。
        "conductor.retire_child": {"task_id": probe_child,
                                   "reason": "探针：只验键集，不真的销号"},
        # 消项（D-68，2026-10-26）：探针给一个不存在的编号 ⇒ 落在 `state=refused`
        # 那一支（逐条 `no_such_item`）。三档共用 `conductor_ack` 里那一个字面量 `data`
        # 字典，所以键集合在这里照样验得全；真跑到 acked / partial / not_yours 三支的
        # 判据在 `tests/test_ack_is_the_hand_and_retire_needs_a_clean_board.py` 的 a/b。
        "conductor.ack": {"item_ids": ["t-999999"], "note": "探针：只验键集，不真的消项"},
        # 作废只验键集：给一个不存在的项号 ⇒ 落在 `refused=[{id,why}]` 那一支，
        # 成功支与它共用同一个 `data` 字典，所以声明的键集合照样验得全。
        "conductor.void_items": {"item_ids": ["t-999999"], "why": "探针：只验键集"},
        # 自己给自己落一条 work 项（D12，2026-10-27）：探针的身份 `t-probe` 在台账里
        # 未必有那一行 ⇒ 落在 `state=refused`（"台账里没有我这一行"）那一支。那一支与
        # 成功支、existing 支共用 `conductor_post_task` 里那一个字面量 `data` 字典，
        # 所以声明的键集合在这里照样验得全；真跑到 posted / existing 两档的判据在
        # `tests/test_a_message_that_asks_for_work_becomes_a_work_item.py` 与
        # `tests/test_tasks_write_port_refuses_forgeries.py`。
        "conductor.post_task": {"summary": "探针：只验键集，不真的落项"},
        # 巡查三件（L1，2026-10-27）：探针都打在"查成了"那一支上（夹具里 `probe_child`
        # 是一行 `running` 的子代理 ⇒ 它就是唯一的活跃子代理），键集合与"读不成"那一支
        # 相同（三件工具的 `data` 都是同一个字面量 dict，三态在格子里、不在键上）。
        "conductor.patrol": {},
        "conductor.review_child": {"code": probe_child},
        # `pass` 那一支不投递任何东西（只落一条痕），所以它是最省的一次探针。
        "conductor.patrol_verdict": {"code": probe_child, "verdict": "pass"},
        # D 的主力动作进装配面（2026-10-27，R-BE4 D1 Phase A）：探针走"命中既有行"那一支

        "attack.check_budget": {"budget": BUDGET},
        # 2026-11-13（R3）：plan 级放弃口。探针放弃夹具里立的那条 `pk` 计划 ⇒ 走成功支
        # （`returns` 那一套键）；已终态再放弃 / 不在册那两档一律 `PlanError` ⇒ 受控
        # `plan_error`，不在 `returns` 里。放弃 `pk` 还腾出一个「同时推进」名额
        # （`PARALLEL_PLANS_LIMIT = 2`）—— 它是 `attack.step` 之后那条 v_sign 分支取样
        # 能再立一条计划的前提，也是本文件其余探针的既有前置。
        "attack.abandon_plan": {"plan_id": plan_id, "reason": "不再需要"},
        # 用另一个 problem_key：夹具里已经立过 "pk"，同一个 key 再来一次走的是
        # 「判重命中」那一支（只有 5 个键）—— 而声明的键集合是"成功创建"那一支的。
        # 观测必须打在声明所描述的那一支上，否则这条判据会假红。
        "attack.create_plan": {"problem": "P2", "problem_key": "pk2", "budget": BUDGET},
        "attack.list_plans": {},
        "attack.pick_next_subgoal": {"subgoals": [{"sid": "s1", "status": "todo"}]},
        "attack.status": {"plan_id": plan_id},
        "attack.step": {"plan_id": plan_id},
        "doc.build_document": {"kind": "note", "title": "T", "claims": [dict(CLAIM)]},
        "doc.compose_claim": {"text": "x", "citations": ["lit:0000"], "evidence_kind": "heuristic", "section": "s"},
        "doc.list_documents": {},
        "doc.register_dependency": {
            "used_by": "0000",
            "kind": "theorem",
            "label": "L",
            "status": "external_unavailable",
            "status_reason": "不在可得范围内",
        },
        "doc.scan_claim": {"claim": dict(CLAIM)},
        # 对应表逐格取数（2026-11-04）：现场由 `_PREREQS` 里的 `_seed_mapping_cells_probe` 铺
        # （命题 9001 + `projects/cells` 的正文与对应表各一份）⇒ 这一趟真的走到 `ok=True` 那一支，
        # `cells` 九格与 `sources` 九格都能一次观察全。
        "doc.mapping_cells": {"project": MAPPING_CELLS_PROJECT, "statement_id": "9001"},
        "doc.paper_compile": {"project": PAPER_PROJECT, "timeout_sec": 60},
        # 附录「Proof manuscripts」三列表（2026-12-02）：同一份论文夹具，走成功支。
        "doc.proof_manuscripts_table": {"project": PAPER_PROJECT},
        # 论文对应表（2026-10-22）：一行实验类环境，指向夹具里真有的 `exp:0000`。
        # 走的是成功支（三份写出来、现读 `state="pass"`）—— 声明里的键集合就是它给的。
        "doc.write_mapping": {
            "project": PAPER_PROJECT,
            "rows": [{
                "kind": "experiment",
                "label": "exp:fixture",
                "env_no": 1,
                "ledger_id": "exp:0000",
                "proof_no": 1,
                "file": MAPPING_ROW_FILE,
                "citation_loc_reason": "探针实验，没有外部引文位置",
            }],
        },
        "fs.delete": {"path": "out/new.txt"},
        "fs.list": {},
        "fs.move": {"src": SOURCE_REL, "dst": f"library/{entry_name('moved.txt', SOURCE_TEXT)}"},
        "fs.read": {"path": SOURCE_REL},
        "fs.search": {"pattern": "abelian"},
        "fs.stat": {"path": SOURCE_REL},
        "fs.write": {"path": "out/new.txt", "content": "hi"},
        # `fs.edit` 只能改已存在的文件，而 `out/new.txt` 会被 `fs.delete` 先删掉
        # （`registry.names()` 是字母序 ⇒ delete < edit < write）⇒ 它有自己的目标文件
        # （`_seed` 里铺的 `out/edit-target.txt`）。
        "fs.edit": {"path": "out/edit-target.txt", "old_string": "hello", "new_string": "hello!",
                    "note": "来源登记：真跑一次定点替换"},
        "graph.build": {},
        "graph.neighbors": {"concept_id": "0000"},
        "graph.relations_between": {"a": "0000", "b": "0001"},
        "graph.stats": {},
        # `draft/37` §134：交接手稿的读面。编号 `0000` 由 `_seed` 真写一份手稿
        # （编号由脚本从 0000 起分配 —— 夹具不自己编文件名，走的是同一条实现）。
        "manuscripts.list": {},
        # 2026-12-13（责任链）：探针没有同族、真实、无活主的稿 ⇒ 走受控拒，
        # 返回 data=None；键名归 `EXECUTED_KEY_SOURCE` 的源码一档（见那一格注释）。
        "manuscripts.adopt_claim": {"manuscript": "manuscripts/B/b-proof-000043.md",
                                    "why": "探针：只验不写的受控拒"},
        # 2026-11-11（P1-7 暴露面）：统一读口。探针不给稿号/路径 ⇒ 走到
        # 「没查成」那一支（`checked=False`），键名归 `CODE_ONLY_KEY_SOURCE`。
        "manuscripts.submission_reading": {},
        # 2026-10-17（方案 1）：这三件原先只在 H 的落库代理里，现在它对 H 可见。
        # 夹具没有 `documents` 行 ⇒ 探针跑不成 ok 分支 ⇒ 键名读自 `_WRITE_TOOL_FUNCTIONS` 的实现。
        "review.review_document": {"doc_id": "0000"},
        "review.verify_fixes": {"doc_id": "0000", "round_no": 1},
        "review.report": {"doc_id": "0000", "round_no": 1, "own_errors": []},
        "manuscripts.read": {"id": MS_ROW_ID},
        # 2026-10-17 新增：文字层抽取（T5 那趟"PDF 正文不可达"的正面补法）。
        # 真抽一次：`library/0000/source.txt` 是夹具里带文字层的那份。
        # 2026-10-17 新增：A 的"PDF → 纯文字稿入库"。夹具那份是纯文本 ⇒ 工具直通入库，
        # 探针真跑得成（所以键由实跑观测，不登记进"键名读自源码"那一档）。
        # 2026-11-22（STRICT-READ-PATHS）：`ocr.*` 的相对路径按唯一真身
        # `store.library_path` 解 ⇒ 给"`library/` 下的相对名"，不给工作区相对写法
        # （`library/…` 前缀是旧形态，工具面会受控拒它；`fs.*` 才是工作区相对）。
        # 2026-11-22（REFVOCAB-SPLIT，strict read）：`text.extract` 与 `ocr.*` 同一套
        # 路径判据（唯一真身 `store.library_path`）⇒ 也给"`library/` 下的相对名"，
        # 不给工作区相对写法（`library/…` 前缀是旧形态，工具面会受控拒它）。
        "text.extract": {"path": FLAT_SOURCE},
        "ocr.backends": {},
        "ocr.detect_text_layer": {"path": FLAT_SOURCE},
        "ocr.run": {"path": OCR_IMAGE_NAME, "backend": "auto"},
        "research.list_gaps": {},
        "research.poll_waiting": {},
        "research.set_status": {"question_id": "0000", "status": "researching"},
        "research.submit_gap": {"question_id": "0000", "topic": "群论", "mode": "topical"},
        "research.write_note": {"question_id": "0000", "note": "n"},
        "review.list_findings": {},
        "review.scan_document": {"doc": _doc_row(), "dependencies": []},
        "search.dedup_check": {"title": "Nobody wrote about this", "year": 2020},
        "search.ingest_local": {"books_dir": "books_probe", "pattern": "*.txt"},
        "search.download": {"url": "https://example.invalid/paper.pdf"},
        # `R2b` ⑱：`search.literature` 的多源分支也要被这次探针见证 ——
    # 声明里的 `sources[]` 是逐源读数的键集合，只有走 `providers=[…]` 才产生得出。
    # 两个名字都在 `provider_enum` 里、且 `P.build_providers` 已被打桩成返回
    # `_StubProvider()`（所以逐个都解析成桩、不联网）。单源分支的覆盖没丢：
    # `tests/test_tools_search_ocr.py` 里那条 `test_single_provider_path_...` 守着它。
    # 2026-10-28（阶段 ③ 2C）：`mode` 从 `topical` 换成 `broad` —— `candidates[]` 多了一格
    # `topic_selfcheck`，它的两片叶子 `state` / `note` 只有 broad 那一支才产生得出来
    # （非 broad 时这一格诚实地是 `null`）。不改这一格，声明里那两个键就永远观测不到
    # （判据会报「声明了但实现没给」），而那不是说谎，是探针没打在那一支上。
    "search.literature": {"topic": "群", "mode": "broad",
                          "providers": ["fixture", "openalex"]},
        "search.local": {"query": "群"},
        # 引文走查（2026-10-15 加）：源必须是盘上已登记的那一篇 ——
        # 夹具里 `_seed()` 铺的正是 `0000`；provider 由 `_StubProvider.walk_citations` 接住。
        "search.walk_citations": {"lit_id": "0000"},
        "search.shelf": {},
        # 批量重取（2026-10-28，阶段 ③ 2B）：`limit` 只是把这一趟压小；
        # 待取的那一行由 `_PREREQS` 里的 `table.create` 先落好。
        "search.retry_pending": {"limit": 5},
        "search.providers": {},
        "search.register": {"title": "新文献", "type_code": "J", "summary": "s",
                            "path": "books_probe/register.txt"},
        # ---- 待新增文献列表（业主 2026-10-20）：七件各探一次 ----
        # `_seed()` 铺了两个委托，对应 Q16 之后「判到一半」与「全判完」这两个不同的形状：
        #   `r-000001`：判到一半（000000 等 admit 探针来判、000003/000005 一直是待裁）；
        #   `r-000002`：铺的时候就已判完（一条 admitted + 一条 rejected，零条待裁）。
        # 为什么 admit_all 的探针必须吃 `r-000002`：Q16 起它是「整批提交 —— 本委托只要还有
        # 一条没判，整批一条都不许入库」，所以它 ok=True 的那一刻只能是「本委托零条待裁」。
        # 拿 `r-000001` 探它，得到的永远是受控拒绝（`undecided_items`），而那不是「没查成」
        # 之外的东西 —— 判据会把它记成跳过，于是声明的键集合一个都没被验到。
        # 委托号一律显式给：默认视图是"当前委托"，而"当前"取决于探针的先后顺序 ——
        # 靠顺序决定参数会让这条判据在改动执行次序时静默换一条分支（同一族的老坑）。
        # `lit.stage_list` 也要给（这一条不是在修红，是顺带合上这句纪律）：默认视图 =
        # 槽位号最大那一行的委托，而探针跑到它时"当前"已经是 `lit.stage_add` 刚建的
        # `r-900001`（槽位号更大）⇒ 默认视图只剩一行、没有同 DOI 的成对行。显式指
        # `r-000001` 读的是 6 行 + 一个重复组：覆盖更宽，也不依赖探针先后。
        # 说明：`duplicate_groups[]` 的两格键名在声明里是散文（没有引号）⇒ 这一改不是
        # 为了补键集合；实测把它退回 `{}` 判据仍然绿（读数：`current='r-900001'`、6 格键
        # 一个不少），区别只在读数是否稳定。
        "lit.overlap_check": {"title": "An unrelated paper about nothing in the library"},
        "lit.stage_add": {"request_id": "r-900001",
                          "entries": [{"title": "探针新增候选", "doi": "10.9001/probe",
                                       "provider": "stub", "relevance": "探针：只验键集"}]},
        "lit.stage_list": {"request_id": "r-000001"},
        "lit.stage_withdraw": {"slot": "000001", "reason_code": "withdrawn_by_reviewer",
                               "note": "探针：内容与本次检索无关"},
        "lit.stage_reject": {"slot": "000002", "reason_code": "rejected_off_topic",
                             "note": "探针：与本次检索无关"},
        # 2026-11-16：`lit.admit` 的探针改用 `items` 形态，逐条带可读性判定
        # （业主裁定 ②：只凭 relevance 不再是判过的全部证据；`litavail` 的四档是
        # 零 schema 的旁路台账）。2026-11-20（裁定 ①）起「仅题录」不再是入库券 ⇒
        # 两条都报 `readable`（证据由 `_PREREQS["lit.admit"]` 在装配之后铺好）。
        # `000004` 仍是 DOI 重复样本（必须落 refused）。
        "lit.admit": {"items": [{"slot": "000000", "availability": "readable"},
                                {"slot": "000004", "availability": "readable"}],
                      "request_id": "r-000001"},
        "lit.admit_all": {"request_id": "r-000002"},
        "table.count": {"table": "statements"},
        # 2026-10-19 晚：`create` / `update` 的探针样品从 `statements` 换成
        # `research_questions` —— `statements` / `dependencies` 已不由通用写口直写
        # （`store.direct_write_refusal`；真机读数 `projects/mp2/sessions/mp2-7.jsonl`
        # 第 97 行）。本判据问的是"`returns=` 与实现给不给同一套键"，与样品表无关：
        # 键集合仍由实跑观测（这两件在 `NO_KEY_SET_EXEMPTIONS` 里，data 是标量）。
        # 2026-11-28（FIXADP D-①）：`research_questions` 的新建也受控拒了（新行只由
        # D 的 `propose_question` 写）⇒ `create` / `delete` 的样品换成 `analysis_reports`
        # （种子表里没有它 ⇒ 这一条新建出来的是 `0000`）；`update` 仍用
        # `research_questions` `0000`（那张表的读改面不受这条闸影响）。
        "table.create": {"table": "analysis_reports",
                         "row": {"kind": "hottest", "summary": "探针"}},
        "table.delete": {"table": "analysis_reports", "id": "0000"},
        "table.get": {"table": "statements", "id": "0000"},
        "table.list": {"table": "statements"},
        "table.schema": {},
        "table.search": {"table": "statements", "query": "group"},
        "table.update": {"table": "literature", "id": "0000",
                         "patch": {"summary": "探针改过的摘要"}},
        "trace.chain": {"relation_ids": ["0000"]},
        "trace.children": {"task_id": probe_root, "depth": 2, "window": 3},
        "trace.concept": {"concept_id": "0000"},
        "trace.literature": {"lit_id": "0000", "max_chars": 200},
        "trace.relation": {"relation_id": "0000"},
        "verify.code_hash": {"path": SOURCE_REL},
        "verify.detect_verifier": {},
        "verify.evidence_for": {"claim_key": "k"},
        "verify.list_experiments": {},
        "verify.run_experiment": {"claim": "c", "claim_key": "k", "script_path": "probes/honest.py"},
        # 专用撤销写口（2026-12-09）：靶子是 `_seed` 铺的 exp:0001（active、同脚本）。
        # 不给 reason_code ⇒ 由 why 里的「重复登记」判成 duplicate_registration（主路径）。
        "verify.void_experiment": {
            "experiment_id": "0001",
            "why": "重复登记：同一脚本同一命题已由 exp:0002 登记",
        },
        # V 的三件（见 EXECUTED_KEY_SOURCE 里那一段注释）：探针不求模型，走"没查成"那条。
        "verify.verify_proof": {"statement_id": "0007", "proof_text": "1. 由定义直接得到。"},
        "verify.list_verifications": {"statement_id": "0007"},
        "verify.read_proof": {"statement_id": "0007"},
        # 被引面（2026-11-28）：靶子是 `_seed` 写出的那一份带依赖段的证明手稿。
        "verify.cited_surface": {"proof_manuscript": CITED_PROOF_REL},
        # ---- L 的三件形式化工具（2026-10-23，147 收口第 6 步）----
        # `formal.check_formal` 的探针打的是受控拒绝那一支（路径越界）：它声明的 15 格
        # （E 的九个 + L 的四格 + `refused` / `refusal_reason`）正是这一支的键集
        # （`agent_l/core.py` 的 `_formal_refusal`）。真跑检查器那一支另给 8 格未声明
        # （`state` / `enabled` / `enabled_source` / `source` / `sha256` / `version` /
        # `note` / `negative_exit_code`，来自 `_finalize` 原样转发桥接层）——
        # 那是 `tools/formal_tools.py` 里那条 `returns=` 的契约缺口（禁改区，留给人审），
        # 不是这条探针该替它抹平的：打在可用支上会让"声明 == 实跑"两个方向都不成立。
        "formal.check_formal": {
            "claim": "探针：两份具名声明 ⇒ 受控拒绝",
            "source": "theorem probe_a : True := trivial\ntheorem probe_b : True := trivial\n",
        },
        # `formalize` 写盘到 `code/formal/<声明名>.lean` 再跑一次检查器 ⇒ 声明里的
        # `path` / `sha256` / `bytes` / `exit_code` 只在这一支上才拿得到。本机 Lean 4.7.0
        # 已在 `settings.json` 的 `toolchain.lean_bin` 登记，`tests/conftest.py` 又把
        # `AGENTFLOW_LEAN_ENABLED` 钉成 "1" ⇒ 探针真的起了一次检查器（秒级返回，
        # 源码是 `theorem … := by decide`，不加载任何库）。
        "formal.formalize": {
            "claim": "探针：1 + 0 = 1",
            "source": "theorem probe_formalize : 1 + 0 = 1 := by decide\n",
            "declaration_name": "probe_formalize",
        },
        # `record` 绑的是"命题 x 产物"两样。夹具里没有 `statements` 行 ⇒ 它走受控拒绝
        # 那一支（`statement_not_found`），而这一支的键集合与成功支逐字相同
        # （`agent_l/record.py` 的 `_RECORD_KEYS`：每一条分支上都成立）⇒ 这条探针照样
        # 验得了"声明 == 实现"。真跑一支需要夹具先铺一条命题，那是另一条判据的事。
        "formal.record": {
            "statement_id": "0000",
            "code_path": "code/formal/probe_formalize.lean",
            "declaration_name": "probe_formalize",
        },
    }


#: 键名的来源（本轮逐个工具的留痕；可审阅，不是报告里的一句话）。
#:
#: 为什么把这件事写成常量并由 `test_key_source_provenance_is_complete_and_accurate`
#: 检查：`returns=` 的键名必须从实现读出来。而"我从实现读出来的"是一句声明,
#: 声明就必须可核。这里把"哪几个工具是真跑出来的、哪几个是读代码读出来的"钉住,
#: 于是下一个人能一眼看出哪些键名还欠一次真跑（而不是"看起来都挺对"）。
#:
#: 分类判据（写死）：
#:   - `EXECUTED`：本轮真跑过一次，且那一次走到了返回数据的成功分支
#:     （`tests/test_tools_returns_declaration.py` 的 `observations` 夹具就是这次真跑）；
#:   - `CODE`：没真跑通过，键名是从实现里（`ok(...)` 的数据字典 / 返回语句）读出来的。
#:     它们要么需要真网络（`search.download` 的成功分支）、要么需要真 OCR 后端
#:     （`ocr.run`）。
EXECUTED_KEY_SOURCE: frozenset[str] = frozenset(
    {
        "conductor.wake_blocked",
        "analysis.register_report",
        # 2026-11-27（CEDT-OWN）：靶子由 `registry` 夹具预造、探针打在主路径
        # （`edited=True`），`returns` 的每一格都观察得到 ⇒ 键名读自实跑观测。
        "analysis.edit_report",
        "attack.check_budget", "attack.create_plan", "attack.list_plans", "attack.pick_next_subgoal",
        "attack.status", "attack.step",
        # 2026-11-13（R3）：探针放弃夹具里那条 `pk` 计划、真跑到了成功支 ⇒ 键名读自实跑观测。
        "attack.abandon_plan",
        "doc.build_document", "doc.compose_claim", "doc.list_documents", "doc.register_dependency",
        "doc.scan_claim",
        "doc.paper_compile",
        # 2026-12-02：第 128 件（附录「Proof manuscripts」三列表）—— 靶子是同一份论文夹具，
        # 探针真跑到了成功支 ⇒ 声明里的键（含 `project`）读自实跑观测。
        "doc.proof_manuscripts_table",
        # 论文对应表（2026-10-22）：探针真跑到了成功支（三份写出来、现读 pass）⇒ 键名读自实跑观测。
        "doc.write_mapping",
        # 对应表逐格取数（2026-11-04，业主「给 G 开发辅助工具直接拿到」）：探针真跑到了
        # `ok=True` 那一支（理论行、九格齐全）⇒ `cells` / `sources` / `channel` / `checked`
        # 的键名读自实跑观测；失败支那两格（`problems[].cell` / `why`）另按条件键取样，见
        # `CONDITIONAL_KEYS` 与 `test_the_incomplete_path_returns_the_problem_cells_it_declares`。
        "doc.mapping_cells",
        "fs.delete", "fs.edit", "fs.list", "fs.move", "fs.read", "fs.search", "fs.stat", "fs.write",
        "graph.build", "graph.neighbors", "graph.relations_between", "graph.stats",
        # 局部树两件（2026-11-10）：探针真跑到了 `ok=True` 那一支（前置铺了命题 9001 ← 9002
        # ← 9003），所以键名读自实跑观测而不是读源码。
        "ledger.resolve", "ledger.expand",
        "manuscripts.list", "manuscripts.read",
        # 2026-12-13（责任链）：探针按 B 的身份对一份真实 b-proof 真跑成功 ⇒ 键名读自
        # 实跑观测（不是源码）。
        "manuscripts.adopt_claim",
        "ocr.backends", "ocr.detect_text_layer",
        "research.list_gaps", "research.poll_waiting", "research.set_status", "research.submit_gap",
        "research.write_note",
        "review.list_findings", "review.record_finding", "review.scan_document",
        # 统一入口（2026-11-01，业主「将 H 的所有机械扫描工具统一成一个方便 H 使用」）：
        # 探针真跑到了三条路径（text_integrity 读成并报出零宽、cites 干净、ledger_match
        # 没给 project ⇒ 如实"没查成"）⇒ 八键与 `bad[]`/`detail[]` 的嵌套键都读自实跑观测。
        # 2026-11-28：`review.scan_text_integrity` 摘件 —— 六类字符的实跑观测由这一格承担
        # （`kinds` 里第一类就是 text_integrity，扫的是同一份 `out/integrity-probe.tex`）。
        "review.scan",
        "search.dedup_check", "search.ingest_local", "search.literature", "search.local",
        "search.providers",
        "search.register",
        "search.shelf",
        # 批量重取（2026-10-28，阶段 ③ 2B）：探针真跑一次 —— 前置在 `_PREREQS` 里
        # 用 `table.create` 落一行「有元数据、有下载地址、没全文」的 literature，
        # 于是它这一趟真的走"逐行 attempt"那条主路径（`rows[]` 非空、四种结局的键
        # 一次见全）。下载器是夹具里的桩（`ST.F.default_downloader` 被打过补丁），
        # 所以这条探针不联网。
        "search.retry_pending",
        "search.walk_citations",
        "table.count", "table.create", "table.delete", "table.get", "table.list", "table.schema",
        "table.search", "table.update",
        "trace.chain", "trace.concept", "trace.literature", "trace.relation",
        "verify.code_hash", "verify.detect_verifier", "verify.evidence_for",
        "verify.list_experiments", "verify.run_experiment",
        # 2026-12-09（专用撤销写口）：探针真跑到了成功支（`_seed` 铺的 exp:0001），
        # 八个顶层键读自实跑观测。
        "verify.void_experiment",
        # V（验证者，F-02 起）的三件只读工具。它们的探针没有模型缝（默认 None）
        # ⇒ `verify.verify_proof` 走 `checked=False, reason="judge_not_wired"` 那一条
        # （同 `verify.check_formal` 的 no_backend：没查成不是工具失败），
        # 而它的键集合在三条返回路径上完全相同 ⇒ 这条探针照样能验"声明 ⊆ 实现"。
        "verify.verify_proof", "verify.list_verifications", "verify.read_proof",
        # 2026-11-28（被引面）：探针真跑到了 ok=True 那一支（`_seed` 铺了那份带依赖段的
        # 手稿）⇒ 七个顶层键与 `surface[]` 的五个嵌套键都读自实跑观测。
        "verify.cited_surface",
        "conductor.summon_many",        "conductor.summon",        "conductor.ledger",        "conductor.stop",        "conductor.resume_brief",        "conductor.cancel",        "conductor.ensure_project",        "conductor.state",        "conductor.role_spec",        "conductor.acceptance",        "conductor.closing", "conductor.status_report", "conductor.board",
        # 自己给自己落一条 work 项（D12，2026-10-27）：探针落在 `state=refused` 那一支，
        # 键名同样是那一个字面量 `data` 字典（见 `tool_params()` 里那一段注释）。
        "conductor.post_task",
        # 广播（S6-b）2026-11-16 已整件退场 ⇒ 不在本集合里（没有可观测的返回面）。
        # 上行（2026-10-19「父子天然双向」）：探针走成功支（`state="escalated"`，
        # 父与会话身份由 `observations` 的 `calling_as` 挂上），键名读自实跑观测。
        "conductor.escalate",
        # 父子链三件（2026-10-24）：`trace.children` / `conductor.watch` 的探针都走到了
        # 返回数据的成功支（`_seed` 铺了两节点树，两个节点的 `chain` / `chain_text`
        # 都是现算的）。`conductor.guide` 的探针走的是受控拒绝那一支（见 `tool_params`
        # 里的注释）；它三档共用一份 `data` 字面量，所以观测一次即可。
        "trace.children", "conductor.watch", "conductor.guide",
        # 文字层抽取：探针真跑（`tool_params()` 给了 `SOURCE_REL`）⇒ 键名读自实现。
        # 待新增文献列表的七件（2026-10-20）：探针都真跑到了 ok 分支（`_seed` 铺了 4 个槽）
        # ⇒ 键名读自实跑观测，而不是读源码。
        "lit.overlap_check", "lit.stage_add", "lit.stage_list", "lit.stage_withdraw",
        "lit.stage_reject", "lit.admit", "lit.admit_all",
        # L 的两件（2026-10-23，147 收口第 6 步）：探针真跑到了带数据的返回支
        # （`formal.formalize` 起了一次真检查器；`formal.check_formal` 那条探针也拿到了
        # 一份带键的 data）⇒ 键名读自实跑观测。两条声明与实跑都对不齐（见下面那条
        # 判据的读数：`returns=` 少了实跑给的格），那是 `tools/formal_tools.py`
        # 里那两条 `returns=` 的缺口，不在本文件的射程内。
        "formal.check_formal", "formal.formalize",
        # D-53 的时钟八件（2026-10-24 晚起，2026-10-27 补齐后三件）：探针都真跑到了
        # ok 分支（起表/起巡查/列表/取消未命中/停未命中/补目的未命中的都是成功读数），
        # 键名读自实跑观测。
        "clock.now", "clock.timer_start", "clock.alarm_start",
        "clock.timer_list", "clock.timer_cancel",
        "clock.periodic_start", "clock.periodic_stop", "clock.timer_purpose",
        # 2026-10-27 第二批的第九件：探针走到"受理了、没有可等的东西"那一支
        # （`requested=true / waiting=false`），键名读自实跑观测。
        "clock.wait_any",
        # 程序两件（G1，2026-10-26）：探针都真跑到了 ok 分支（列表是"查成了、没有
        # 程序在跑"；停下是"查过了、没有这一条"），键名读自实跑观测。
        "program.list", "program.stop",
        # 巡查三件（L1，2026-10-27）：三件都真跑到了"查成了"那一支（夹具里
        # `probe_child` 是唯一的活跃子代理）——`conductor.patrol` 列出一条、
        # `conductor.review_child` 拿到那一项、`conductor.patrol_verdict(pass)` 落了
        # 一条痕；键名读自实跑观测，三态在格子里不在键上。
        "conductor.patrol", "conductor.review_child", "conductor.patrol_verdict",
    }
)

#: 键名只能从代码读出来的那些工具（见 `EXECUTED_KEY_SOURCE` 的判据）。
CODE_ONLY_KEY_SOURCE: dict[str, str] = {
    # 2026-10-28（D-08）：作废只写台账那几行，探针拿不到 ok 分支（夹具里没有
    # "已静默子代理 + 它名下 ack-only 通知"这一对），键名逐字读自 `conductor_void_items`
    # 的 `data` 字典。
    "conductor.void_items": "只写 tasks 那几行的 item_state/item_close/inputs；返回 voided/refused 两条清单，键名读自 `conductor_void_items` 的 data。",

    # 三件审校写工具：探针拿不到 ok 分支（夹具没有 documents 行）⇒ 键名读自实现。
    "review.review_document": "写 `review_findings` 行并改 `documents.status`；"
                             "返回值由 `_review_review_document_tool` 的 ok/fail 决定。",
    "review.verify_fixes": "复审：返回 fixed/open 计数与仍开着的 finding 列表。",
    "review.report": "落 markdown 报告；返回 path/chars/findings 计数。",
    "search.download": "需要一次成功的真实下载才能观测 ok 分支（`_h_download` 的 data 字典）；"
    "本机没有可用的下载目标，实测得到的是 fail 分支 ⇒ 键名逐字读自源码。",
    "text.extract": "它要一份**有文字层**的原件才能观测 ok 分支，而声明判据的夹具里"
    "没有带文字层的 PDF（`SOURCE_REL` 是 `.txt`；写盘还要 workspace）⇒ 探针只会得到 "
    "no_text_layer/其他失败档，键名逐字读自 `_h_extract` 的 `ok({...})`。",
    "ocr.run": "需要真的 OCR 后端（easyocr/pytesseract）。本机 torchvision↔numpy ABI 冲突会先炸；"
    "即使注入桩后端也只验证到「编排层」。data 字典的键名逐字读自 `_h_run`。",
    # L 的第三件（2026-10-23，147 收口第 6 步）：探针跑的是受控拒绝那一支
    # （夹具里没有 `statements` 命题行 ⇒ `statement_not_found`），没走到"登记成一行"的
    # 成功支 ⇒ 按本表的分类判据它属于"没真跑通过"，键名读自实现
    # （`agent_l/record.py` 的 `_RECORD_KEYS`：每一条分支上都成立）。
    "formal.record": "成功支要求夹具先有一条 `statements` 命题行（探针只走到受控拒绝"
    "`statement_not_found`）⇒ 键名读自 `agent_l/record.py` 的 `_RECORD_KEYS`。",
    # D-59 的销号工具：探针的身份（`t-probe`）不是 `probe_child` 的父 ⇒ 它走的是
    # `state=refused` 那一支（受控拒绝），而不是"销掉了一行"那一支。键名读自
    # `conductor_tools.conductor_retire_child` 里那一个字面量 `data` 字典 —— 三档
    # （retired / refused / unknown）共用它，所以三条支的键集合逐字相同；真的跑到
    # 三分支的判据在 `tests/test_a_parent_retires_its_finished_child.py`。
    "conductor.retire_child": "成功支要求『调用者就是那个子的父』（探针身份是 `t-probe`，"
    "而 `probe_child` 的父是 `probe_task_root`）⇒ 探针落在 `state=refused` 那一支；"
    "键名读自 `conductor_retire_child` 里那个三档共用的 `data` 字面量。",
    # D-68 的消项工具：探针给一个不存在的编号 ⇒ `state=refused`（逐条 `no_such_item`）。
    # 键名读自 `conductor_ack` 里那个所有分支共用的 `data` 字面量。
    "conductor.ack": "成功支要求『那几条板项的收件人就是调用者』（探针的编号不存在）⇒ "
    "探针落在 `state=refused` 那一支；键名读自 `conductor_ack` 里那个共用的 `data` 字面量。",
    # 2026-11-11（P1-7 暴露面）：`submission_reading` 的探针夹具里没有一份证明稿
    # （也没有 `mss:` 记号）⇒ 只能走到「没有手稿路径 / 稿号 ⇒ 这一格没查成」那一支。
    # 键名逐字读自 `manuscriptsubmission.submission_reading` 末尾那个 `out` 字典 ——
    # 它是全分支共用的（`checked` 只在最后翻），所以三条支的键集合逐字相同。
    "manuscripts.submission_reading": "探针夹具里没有证明稿 / `mss:` 记号 ⇒ 走"
    "「没有手稿路径 / 稿号」那一支；键名读自 `manuscriptsubmission.submission_reading` "
    "末尾那个全分支共用的 `out` 字典。",
}

#: `EXECUTED` 里带保留的那一条：真跑过，但那一次用的是桩 provider。
#: 留痕的理由是「候选字段是桩的输出形状」——真实 provider 可能出现桩没有的字段，
#: 而本条判据抓不到"给了却没声明"。写在常量里，免得被当成"这条已经完全核实"。
EXECUTED_WITH_CAVEAT: dict[str, str] = {
    "search.literature": "`observations` 夹具里走的是成功分支，但 provider 是**桩**："
    "候选的字段形状来自桩，不等于真实 provider 的全部字段（`authors`/`venue` 等本身来自 "
    "`providers.Candidate` 的 to-dict 形状，已按该形状声明）。",
}


#: 破坏前置数据的工具必须最后跑：`fs.move` 会把 `SOURCE_REL` 搬走，而
#: `fs.read` / `ocr.detect_text_layer` / `verify.code_hash` / `trace.literature` /
#: `verify.run_experiment` 都读它；`table.delete` 依赖 `table.create` 刚建的那一行。
#: 顺序是判据的一部分：顺序错了会让本来能跑的工具变成 ok=False ⇒ 白白多一个跳过。
MUTATING_LAST: frozenset[str] = frozenset(
    {
        # 2026-10-29：它会直写 tasks（翻 item_state）并起一条同号循环。
        "conductor.wake_blocked",
        "conductor.summon",
        "conductor.stop",
        "conductor.cancel",
        "conductor.ensure_project",
        # 上行（2026-10-19）：它往会话里追加一条留言 + 一条 `agent_escalation` ⇒
        # 与别的破坏前置数据的工具同档，排在后面跑（它读的是"我是谁/父是谁"那套上下文）。
        "conductor.escalate",
        # 沿秘书链指导（2026-10-26）：链尾那一跳会开一条板项、每一跳都写一行转发台账
        # （写 `tasks` 与 `out/secretary/relay.jsonl`）⇒ 排在后面，免得 `conductor.board` /
        # `conductor.ledger` 的探针读到它多出来的行。探针本身落在受控拒绝那一支（不写）。
        "conductor.guide",
        # 销号（D-59）：成功那一支会写名册三份台账与一条消边；探针落在受控拒绝那一支
        # （一行都不写），但它与"能销"只差一步上下文 ⇒ 排在后面，免得挡住别人的读数。
        "conductor.retire_child",
        # 消项（D-68）：成功那一支会改 `tasks` 的 item_state 并追加一条事件；探针落在
        # `no_such_item` 那一支（一行都不写），同样排在后面。
        "conductor.ack",
        # 时钟里会改 `out/clock` 状态的那几件（2026-10-27）：起周期性巡查会让
        # `clock.timer_list` 的 `periodics` 读数多一条（别的探针读同一份簿记），
        # 所以它与停巡查、补目的一起排到后面。三件的探针本身都只落在"受理/未命中"
        # 那一支（不报醒、不删别人的条目），排在后面只是为了读数的先后稳定。
        "clock.periodic_start",
        "clock.periodic_stop",
        "clock.timer_purpose",
        "fs.move",
        "fs.delete",
        "fs.write",
        # 2026-12-13（责任链）：认领会写占用登记与认领台账 ⇒ 排在后面；探针本身走受控拒。
        "manuscripts.adopt_claim",
        # 专用撤销写口（2026-12-09）：它把 exp:0001 改成 voided ⇒ 排在后面，
        # 免得别的实验读数探针看到一行已撤销的靶子。
        "verify.void_experiment",
        "fs.edit",
        # 2026-11-27（CEDT-OWN）：它改的是 `registry` 夹具里预先造好的那一份报告
        # （正文另存 `.r1.md`、行上追加一条留痕）⇒ 排在后面，免得别的探针读到改后的读数。
        "analysis.edit_report",
        "search.register",
        # 批量重取（2026-10-28，阶段 ③ 2B）：它会把 `path` / `download` 写回 literature
        # ⇒ 与 `search.register` / `lit.admit*` 同档，排在读那张表的探针之后。
        "search.retry_pending",
        "doc.build_document",
        "doc.register_dependency",
        "table.create",
        "table.update",
        "table.delete",
        "research.submit_gap",
        "research.set_status",
        "research.write_note",
        "attack.create_plan",
        "attack.step",
        # 2026-11-13（R3）：放弃写 `attack_plans`/history 一行 ⇒ 与上面两件同档；探针
        # 放弃的是夹具那条 `pk`，不碰 `attack.status`/`attack.step` 之后再立的计划。
        "attack.abandon_plan",
        "verify.run_experiment",
        # 待新增文献列表里会写 literature 的两支（2026-10-20）：它们必须在别的探针
        # 之后跑 —— `lit.admit` / `lit.admit_all` 会往 `literature` 加行，而
        # `search.local` / `trace.literature` / `table.count` 那些探针读的是同一张表。
        # 三支 stage_* 只写 `lit_candidates`，没有先后要求，留在字母序里。
        "lit.admit",
        "lit.admit_all",
    }
)


# ---------------------------------------------------------------- 桩（不联网的注入）
#
# 为什么必须有桩：`search.*` / `ocr.*` 是真的会联网/起子进程的（`search.providers`
# 逐个发探测请求、`search.literature` 走 provider、`search.download` 抓 URL、
# `ocr.backends` 会真的 mkdir ~/.EasyOCR 并 import easyocr）。在一条判据测试里
# 联网有三个坏处：慢、不确定（429/超时会让 ok=False ⇒ 白白多一个「跳过」）、
# 且会对外发请求。桩仍然走真实的 handler（分支没有被绕过），
# 所以子集判据照样打在实现上。


class _StubProvider:
    """最小 provider：固定回一个候选，不发任何请求。"""

    name = "openalex"

    def __init__(self) -> None:
        self.stats: dict = {"stub": True}
        self.last_query_text = "stub query"
        self.last_filter_notes: list = []
        self.last_filtered_out = 0

    def search(self, topic: str, mode: str = "topical", description: str = "", limit: int = 10) -> list:
        from agentflow import providers as P

        return [
            P.Candidate(
                title="Stub abelian groups",
                year=1930,
                doi="10.1000/stub",
                type_code="J",
                provider="openalex",
                summary="stub",
            )
        ]

    def walk_citations(self, *, doi: str | None = None, openalex_id: str | None = None,
                       direction: str = "backward", limit: int = 20) -> list:
        """引文走查那一支的桩（`search.walk_citations` 的探针要走到成功分支）。

        为什么桩也必须覆盖它：`_h_walk_citations` 在 provider 没有这个方法时
        走的是 `fail(kind="provider_cannot_walk")` —— 那是"没查成"，
        而本文件的 `MAX_SKIPPED = 0` 不许把"没查成"读成"一致"。
        `raw` 里带上 `is_oa` / `pdf_url_source` / `openalex_id` 三格：它们是
        该工具返回的逐条读数（声明里承诺了这三格）。
        """
        from agentflow import providers as P

        return [
            P.Candidate(
                title=f"Stub cited by {doi or openalex_id or 'unknown'}（{direction}）",
                year=1999,
                doi="10.1000/stub.cited",
                type_code="J",
                provider="openalex",
                summary="stub",
                raw={"is_oa": True, "pdf_url_source": "best_oa_location.pdf_url",
                     "openalex_id": "W0000000001"},
            )
        ]


class _StubDownloadResult:
    """`fetch` 层的下载结果（字段与 `_h_download` 读的逐个对齐）。"""

    def __init__(self, url: str) -> None:
        self.ok = True
        self.error = None
        self.http_status = 200
        self.bytes = 42
        self.sha256 = "0" * 64
        self.path = Path(tempfile.gettempdir()) / "agentflow_returns_gate_stub.pdf"
        self.url = url
        # 2026-10-28（阶段 ③ 2B）：`fetch.FetchResult` 的受控档也要在这个桩上有
        # （`kind=None` = 干净成功）。`search.retry_pending` 是逐行读 kind 的
        # （失败要按 429/404/403 分处置），缺了它这一格 AttributeError 会把探针
        # 打成 `kind=unexpected` —— 那是"桩不满足真实契约"，不是工具缺陷。
        self.kind = None


class _StubDownloader:
    """最小下载器：不联网，回一个固定的成功结果。"""

    max_bytes = 50 * 1024 * 1024

    def download(self, url: str, dest: Path, hint: str = "paper") -> _StubDownloadResult:
        dest.mkdir(parents=True, exist_ok=True)
        return _StubDownloadResult(url)


class _StubOcrBackend:
    """最小 OCR 后端：produces_text=True、可用，回固定文本。"""

    name = "easyocr"
    produces_text = True

    def __init__(self) -> None:
        self.checks: dict = {"role": "测试桩"}

    def available(self, *, refresh: bool = False) -> tuple[bool, str]:  # noqa: ARG002
        return True, "桩：总是可用"

    def ocr_image(self, image: object, languages: object) -> str:  # noqa: ARG002
        return "stub ocr text"


# ---------------------------------------------------------------- 观测结果


class Observation:
    """一个工具那一次调用的观测结果。

    `keys` 返回 `None` 表示「这一次调用没能给出可比的键集合」（失败、或 data 不是对象）
    —— 它与「返回的键集合是空集」是两件不同的事，所以不折叠成 `set()`（三态纪律）。

    `declared_keys` 的正则会连嵌套键一起抽（``{'neighbors':[{'relation_ids'}]}``
    会抽出 ``relation_ids``），所以「实际键集合」也必须是递归的 —— 否则
    仓库里原本就合规的那些声明（`graph.neighbors` / `graph.relations_between` /
    `doc.list_documents` / `review.list_findings`）会在本判据下假红。
    这一点是本轮实测出来的：先把 nested 键算进来，判据才对得上解析器的口径。
    """

    def __init__(self, name: str, ok: bool, kind: object, error: object, data: object, meta: dict):
        self.name = name
        self.ok = ok
        self.kind = kind
        self.error = error
        self.data = data
        self.meta = meta

    @property
    def keys(self) -> set[str] | None:
        """data 里出现过的全部字典键（含嵌套）；data 不是对象时返回 None。"""
        if not isinstance(self.data, dict):
            return None
        out: set[str] = set()
        _collect_keys(self.data, out)
        return out

    @property
    def top_keys(self) -> set[str] | None:
        """只取 data 顶层的键（诊断用：`ok=False` 时人一眼看出缺的是哪一层）。"""
        return set(self.data) if isinstance(self.data, dict) else None

    @property
    def comparable(self) -> bool:
        """能不能做键比对：只有「查了、且返回对象」才算。"""
        return self.ok and isinstance(self.data, dict)


def _collect_keys(value: object, out: set[str]) -> None:
    """递归收集 `value` 里出现过的字典键（数组里的对象也算）。

    `depth` 不设上限是刻意的：声明的嵌套深度就是实现的嵌套深度，多下一层不会误伤
    （本仓库的数据最深也就三四层：`data.tables.<表名>.fields[]`）。
    """
    if isinstance(value, dict):
        for k, v in value.items():
            out.add(str(k))
            _collect_keys(v, out)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _collect_keys(item, out)


# ---------------------------------------------------------------- 夹具


def _seed(store: Store, root: Path) -> None:
    """铺一份「每个工具都有东西可查」的最小自洽数据集。"""
    add_request(store, "r-0001", done=True, result_lit_ids=["0000"])
    add_literature(
        store,
        "0000",
        title="Commutativity in abelian groups",
        path=FLAT_SOURCE,
        processed=True,
        source_request_ids=["r-0001"],
        doi="10.1000/demo.abelian",
        year=1930,
    )
    add_concept(store, "0000", "group", related_concepts=["0001"])
    add_concept(store, "0001", "abelian group", related_concepts=["0000"])
    add_relation(
        store,
        "0000",
        ["0000", "0001"],
        "0000",
        quote="An abelian group is a group in which the commutative law holds.",
        group_key="0000|0001",
    )
    write_library_file(store, FLAT_SOURCE, SOURCE_TEXT)
    # `fs.edit` 的观测目标：给它一份只属于这一次观测的小文件，别去改别的工具
    # 还要读的东西（`SOURCE_REL` 与 `probes/honest.py` 后面都有别的工具要看）。
    edit_target = store.root / "out" / "edit-target.txt"
    edit_target.parent.mkdir(parents=True, exist_ok=True)
    edit_target.write_text("hello\n", encoding="utf-8", newline="")
    # 真图片（`ocr.run` 只收 PDF/图片）。用 Pillow 造，避免手写 PNG 字节出错。
    from PIL import Image

    image_path = store.root / OCR_IMAGE_REL
    image_path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (8, 8), "white").save(image_path)
    with store.tx("research_questions", actor="test", note="fixture") as tx:
        tx.upsert(
            "research_questions",
            S.ResearchQuestion(
                question_id="0000",
                question="群为何可交换？",
                origin="fixture",
                related_concept_ids=["0000"],
                priority="high",
                created_at=TS,
                updated_at=TS,
            ).to_dict(),
        )
    with store.tx("documents", actor="test", note="fixture") as tx:
        tx.upsert("documents", _doc_row())
    # 交接手稿（`draft/37` §134）：`manuscripts.read` / `manuscripts.list` 要有东西可读。
    # 编号不写死：让 `manuscripts.write` 按当前宽度分配（`schema.format_id`），观测参数才与实现同源。
    _ms = MS.write(store.root, sender="D", recipient="F", title="夹具手稿",
                   body="铺夹具用的最小交接手稿。\n", summary="只验键集")
    assert _ms["id"] == MS_ROW_ID, _ms
    # 2026-12-13（责任链）：`manuscripts.adopt_claim` 的探针要一份同族、真实、无活主的
    # 证明稿；它是写口，键集合必须由成功支观测（不是从源码读）。
    bms = store.root / "manuscripts/B/b-proof-000043.md"
    bms.parent.mkdir(parents=True, exist_ok=True)
    bms.write_text("# B 的证明手稿（夹具）\n\n## 命题\n\n设 f 连续。\n\n## 证明\n\n"
                   "取 delta=epsilon。\n", encoding="utf-8", newline="\n")
    with store.tx("experiments", actor="test", note="fixture") as tx:
        tx.upsert(
            "experiments",
            S.Experiment(
                experiment_id="0000",
                claim="c",
                claim_key="k",
                # `CLAIM` 是 `evidence_kind="proof"` 的探针，而 `D-1` 的写入期判据
                # 要求它引用的实验本身就是 proof 级（并带检查器输出与受检命题）。
                method="formal",
                result="supports",
                evidence_kind="proof",
                negation_kind="not_proved",
                # 证明行的 `verifier_output` 必须是绑了被检查声明名的诊断
                # （`R2-AN-2`）：从前这里写的是 `"Lean4: no goals"`，
                # 那种输出里没有声明名 —— 行标着 `proof` 而依据读不出来，
                # 是夹具在说假话。本文件不跑 `verify_all`，所以变严的审计判据
                # 没有红它，但夹具仍按检查器真跑过的形态写
                # （`draft/28` §41.4：改夹具，不许放宽判据）。
                verifier_output="'k' does not depend on any axioms",
                verifier_subject_key="k",
                created_at=TS,
            ).to_dict(),
        )
        # `verify.void_experiment` 的靶子（2026-12-09 专用撤销写口）：必须有一条
        # active、带 code_path + 64 位 code_hash 的实验行。脚本落在盘上，撤销走
        # `duplicate_registration`（同脚本、同命题，所以不是 code_changed）。
        _void_rel = "probes/void_probe.py"
        _void_path = root / _void_rel
        _void_path.parent.mkdir(parents=True, exist_ok=True)
        _void_body = b"print('void probe')\n"
        _void_path.write_bytes(_void_body)
        tx.upsert(
            "experiments",
            S.Experiment(
                experiment_id="0001", claim="撤销探针", claim_key="void-probe",
                method="numeric", result="inconclusive", evidence_kind="heuristic",
                negation_kind="not_proved", code_path=_void_rel,
                code_hash=hashlib.sha256(_void_body).hexdigest(),
                created_at=TS, created_by="agent-E",
            ).to_dict(),
        )
    # `D-1`：proof 级断言的落点必须真的在盘上（`check_proofs` 会 `is_file()`）。
    proof_file = root / PROOF_REL
    proof_file.parent.mkdir(parents=True, exist_ok=True)
    proof_file.write_text("theorem fixture : True := trivial\n", encoding="utf-8")
    # `verify.cited_surface` 的靶子：一份带依赖段的证明手稿（理由见 `CITED_PROOF_REL`
    # 那段注释）。依赖段走 `depsection.render_dependency_section` 渲染 —— 渲染与解析
    # 必须同源，夹具不手抄表格式。
    from agentflow import depsection as _DS

    cited_file = root / CITED_PROOF_REL
    cited_file.parent.mkdir(parents=True, exist_ok=True)
    cited_file.write_text(
        "## 命题\n\n夹具命题：引理 000000 成立。\n\n"
        "## 证明\n\n1. 由引理 000000 直接得到。\n\n"
        + _DS.render_dependency_section(
            [{"quote": "由引理 000000", "stmt_id": "000000", "step": 1}]),
        encoding="utf-8")
    # 一条审校发现：`review.list_findings` 的 `returns=` 声明了 findings[] 里的嵌套键
    # （finding_id/doc_id/kind/level/target/message/evidence/status）。表里必须有行，
    # 否则那一支返回空数组 ⇒ 嵌套键一个都观察不到 ⇒ 已有声明会被这条判据假红。
    # 这不是"为了让测试变绿而造数据"：判据要问的正是"实现到底给不给这些键"，
    # 而空表压根没回答这个问题。
    with store.tx("review_findings", actor="test", note="fixture") as tx:
        tx.upsert(
            "review_findings",
            S.ReviewFinding(
                finding_id="0000",
                doc_id="0000",
                kind="unsupported_claim",
                level="warning",
                target="claim-1",
                evidence="citations=[]",
                message="夹具发现",
                created_at=TS,
            ).to_dict(),
        )
    probes = root / "probes"
    probes.mkdir(parents=True, exist_ok=True)
    (probes / "honest.py").write_text(HONEST_PROBE, encoding="utf-8")
    # 待新增文献列表（业主 2026-10-20）：`lit.*` 的七件探针要有东西可动。
    # 第 1 个委托 `r-000001`（六个槽）是「判到一半」的形状 —— 它的槽位号最小，于是不会被
    # 「当前委托」（= 槽位号最大那一行的委托）选中，`lit.stage_list` 的探针显式指着它。
    #   000000 → `lit.admit` 探针（会被准入）
    #   000001 → `lit.stage_withdraw` 探针（会被撤）
    #   000002 → `lit.stage_reject` 探针（会被拒）
    #   000003 → 一直是待裁：它是「本委托还有未判的行」这个读数的稳定样本
    #            （若把 `lit.admit_all` 的探针指回这个委托，提交闸必须因此拒绝 —— 见 ④ 的
    #            反真空读数；这一条不靠探针先后顺序，因为 `lit.admit` 只判 000000/000004 两条）
    #   000004 → `lit.admit` 探针里的 DOI 重复样本（必须落 refused，于是
    #            `refused[]` 的嵌套键 `why`/`code`/`overlap` 才有观测对象）
    #   000005 → 与 000004 同 DOI：`lit.stage_list` 的 `duplicate_groups[]` 要有一个非空组
    #            （否则它声明的 `key`/`slots` 两格永远观测不到）；它自己也一直是待裁
    # 题名刻意互不相同、也不与本地那篇（`Commutativity in abelian groups`）重叠到
    # 阈值以上：否则"高重叠要 new_content"那条判据会在这里先开火，探针就落到另一条分支
    # —— 而声明的键集合写的是成功支（同 `attack.create_plan` 那条注释的道理）。
    staged_rows: dict[str, S.LitCandidate] = {}
    with store.tx("lit_candidates", actor="test", note="fixture") as tx:
        for slot, title, doi in (
            ("000000", "Staged preprint on modular forms", "10.9000/staged.one"),
            ("000001", "Staged survey on spectral gaps", "10.9000/staged.two"),
            ("000002", "Staged note on K(m) spectra", "10.9000/staged.three"),
            ("000003", "Staged essay on zeta regularisation", "10.9000/staged.four"),
            ("000004", "Staged duplicate of the local paper", "10.1000/demo.abelian"),
            ("000005", "Another staged duplicate of the local paper", "10.1000/demo.abelian"),
        ):
            row = S.LitCandidate(
                slot=slot, request_id="r-000001", batch=1, status="pending", title=title,
                doi=doi, provider="stub", year=2020, type_code="J",
                summary="夹具里的待审候选", relevance="夹具：与本次检索相关",
                added_at=TS,
            )
            row.validate()
            tx.upsert("lit_candidates", row.to_dict(), note="fixture")
            staged_rows[slot] = row
    # 抽读回执 / `readable` 证据不在这里铺：`fs_tools.register` 装配注册表时会
    # `fs_observation.clear()`（一次性装配清空观察台账），于是 `_seed` 里写下的
    # `fs.read` 观察活不到探针那一趟。它落在 `_PREREQS["lit.admit"]`
    # （`_seed_readable_evidence`）：那次在 `calling_as` 里、注册表已经装好之后执行。
    #
    # 2026-11-20（业主裁定 ①「没有正文不许判收」）：`metadata_only` 不再是入库券 ——
    # 它连同 `extract_failed` 一起在 `litstage._read_evidence_gate` 里落 `no_content`，
    # 整批受控拒。于是探针从前那两条 `metadata_only` + `extract_failed` 的样本会
    # 变成"没跑起来"（`skipped`），`lit.admit` 声明的键集合一个都验不到。
    # 现在前置铺的是闸要的三样证据（`cand-<槽>.txt` 的抽读回执 + 版本 + `fs.read`
    # 观察 + 正文比摘要多 ≥500 字），与真机 `text.extract` → `fs.read` 的路径同形；
    # 000004 仍是 DOI 重复样本：它只有在"可读"这一档才走得到逐条 DOI 判重，
    # 于是 `refused[]` 的 `why` / `code` / `overlap` 三格才有观测对象。
    # 声明面一个字没动，闸的口径也没动 —— 改的是探针前置数据。
    # 第 2 个委托 `r-000002`：铺的时候就已经判完（零条待裁），是 `lit.admit_all` 探针
    # 唯一能走到 ok 分支的形状（Q16 的提交闸：本委托只要还有一条没判，整批都不许入库）。
    # 两行刻意一条 admitted、一条 rejected：报告的两个块（已入库 / 未入库）都有真行可数，
    # 于是探针验的是"判完之后收口"这条主路径，而不是"这个委托一条候选都没有"那种退化读数。
    with store.tx("lit_candidates", actor="test", note="fixture") as tx:
        for row in (
            S.LitCandidate(
                slot="000006", request_id="r-000002", batch=1, status="admitted",
                title="Judged and admitted before the batch call", doi="10.9000/judged.one",
                provider="stub", year=2021, type_code="J", summary="夹具里已判完的那两条之一",
                relevance="夹具：判过了，与本次检索相关", lit_id="0000", admitted_at=TS,
                added_at=TS,
            ),
            S.LitCandidate(
                slot="000007", request_id="r-000002", batch=1, status="rejected",
                title="Judged and rejected before the batch call", doi="10.9000/judged.two",
                provider="stub", year=2021, type_code="J", summary="夹具里已判完的那两条之一",
                relevance="夹具：判过了，与本次检索无关", reason_code="rejected_off_topic",
                reject_reason="夹具：判过了、与本次检索无关", added_at=TS,
            ),
        ):
            row.validate()
            tx.upsert("lit_candidates", row.to_dict(), note="fixture")
    # 夹具自检（G12）：上面两个委托的形状是 `lit.admit_all` 那条探针的前提，不是摆设。
    #  - `r-000002` 必须是「已判完但有行」：把这两行搬走之后，探针照样 ok=True（一个
    #    一条候选都没有的委托也是"判完了"），键集合也照样对得上 —— 于是判据绿着，却一次
    #    都没回答"判完之后收口"这条主路径。那种绿就是本文件一直在防的真空。
    #  - `r-000001` 必须还有待裁的行：它是"把探针指回旧参数就会红"这条反真空的另一半，
    #    见 `lit.admit_all` 探针参数那里写的那段。
    # 两行断言写在这里（而不是另开一条用例）：它们是夹具自己的形状，形状不对时每条用例的
    # 读数都会跟着歪，越早红越好（同上面 `_ms["id"]` 那条断言的做法）。
    from agentflow.litstage import list_candidates as _list_candidates

    _batch_shape = _list_candidates(store, request_id="r-000002")["counts"]
    assert _batch_shape["pending"] == 0 and _batch_shape["admitted"] == 1 \
        and _batch_shape["rejected"] == 1, (
        "夹具里的 r-000002 应当是「已经判完、且一收一拒」那一档（`lit.admit_all` 的探针"
        f"只有在这个形状上才验得到主路径），实际 counts={_batch_shape}"
    )
    assert _list_candidates(store, request_id="r-000001")["counts"]["pending"] >= 2, (
        "r-000001 必须留着待裁的行：没有它，把 `lit.admit_all` 的探针参数指回旧值也照样绿"
        "（反真空会断），实际 counts="
        f"{_list_candidates(store, request_id='r-000001')['counts']}"
    )
    # 父子链（2026-10-24 业主裁定「普通代理能追一层，M能想追几层追几层」）：
    # `trace.children` / `conductor.watch` 要有一棵真的树才走得到返回数据的成功支。
    # 根与一个直接下级就够：前者验"看自己"，后者验"看下级"与嵌套键。
    # 编号由 `Conductor` 现发（不写死），探针参数从 `_ALLOCATED` 取同一份。
    from agentflow.conductor import Conductor, LocalBackend

    cond = Conductor(store, policy=None, backend=LocalBackend({}))
    task_root = cond.open_top_level_run("M", "探针：父子链的根")
    task_child = cond._write_new_row(
        {"role": "D", "action": "write_report", "called_by": "M",
         "parent_task_id": task_root, "depth": 2, "input_key": "probe:child",
         "status": "running", "outcome": None, "refusal_reason": None,
         "instance": "", "detail": "探针：根名下的一件活", "error": None,
         "started_at": TS, "ended_at": None, "tokens": 0, "usd": 0.0,
         "artifacts": [], "inputs": []},
        note="fixture:task-chain")
    _ALLOCATED["probe_task_root"] = str(task_root)
    _ALLOCATED["probe_task_child"] = str(task_child)


class _RoleGateBypassedRegistry(ToolRegistry):
    """测试专用子类：本文件的判据要逐个工具跑一遍，而工具面跨越每个角色。

    `P-14` 把"这次是谁在调"做成调用期判据（`_callable_for`），于是没有任何一张正常注册表能调全部工具 —— 那是设计意图（只读角色拿不到写工具）。
    本文件的判据是"`returns=` 与实现逐条一致"，与权限无关，所以这里只覆写那一个谓词。

    为什么这是可接受的、而不是"测试把门拆了"：
    1. 覆写发生在本文件的子类上，生产类 `ToolRegistry` 一字未改
    （`test_tools_base.py` / `test_tools_readonly_roles.py` 有成对负控守着那个谓词）；
    2. 夹具里断言每个工具都至少属于一个角色（`_every_tool_has_a_role`）——
    于是"绕过"与"工具根本没挂给任何人"仍然分得开（后者是真实的声明缺陷）。
    """

    def _callable_for(self, spec, role, *, include_registered_writers):  # type: ignore[override]
        return None


#: 刻意"不属于任何角色"的工具（`roles=()`）。
#:
#: 为什么需要这张表：`roles=()` 是一个真实声明（"这个工具不属于任何角色"），不是
#: "声明缺失"（见 `tools/base.py::ToolSpec.__post_init__` 的那一段：只核"是元组"）。
#: 而"每个工具都该挂给某个角色"仍然是一条值得守的纪律 —— 所以加一条豁免必须写在这里，
#: 与 `KNOWN_EXEC_TOOLS` 同一条口径（谁动了这件事谁就得改这一行）。
#:
#: 2026-10-22 晚裁定（业主逐字：「E 的 Lean 侧开关全写死成关闭」）之后，
#: `verify.check_formal` 的 `roles` 收成 `()`：工具仍装配着、函数本体一行没删，
#: 但它不再属于任何角色（判据见 `tests/test_e_lean_side_is_hard_off.py` 第 1 条）。
NO_ROLE_BY_DESIGN = frozenset({"verify.check_formal"})


def _every_tool_has_a_role(reg: ToolRegistry) -> list[str]:
    """返回"一个角色都拿不到、又不是刻意如此"的工具名（空列表 = 都真的挂给了某个角色）。"""
    return sorted(s.name for s in reg._specs.values()
                  if not s.roles and s.name not in NO_ROLE_BY_DESIGN)


@pytest.fixture
def registry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ToolRegistry:
    """一个装齐 全部工具的注册表（联网工具用桩注入，不动装配代码）。

    `monkeypatch` 在夹具结束时自动还原，所以打桩不会泄漏到别的测试文件 ——
    这一点很重要：判据测试里的桩若泄漏，「别的测试变成了在测桩」是没有任何报错的。
    """
    store = Store(tmp_path / "ws")
    store.init()
    _seed(store, store.root)
    # `conductor.acceptance` 要一张真的验收表才走成功支：给夹具造一张最小的
    # （十行的形态与项目脚本产出的一致 —— 表头 + 一行判据）。
    # 登记本地目录的探针要有真目录（否则那一步是 `io_error` ⇒ "没查成"）：
    _books = store.root / "books_probe"
    _books.mkdir(parents=True, exist_ok=True)
    (_books / "probe.txt").write_text("探针书。\n", encoding="utf-8")
    # 2026-11-21 DGWIDE ①：`search.register` 的题录直登（path=None）也按声明 fail-closed 拒。
    # 这份探测目标只服务 `search.register` 的成功支，与 ingest_local 的 `probe.txt` 分开，
    # 免得前一个探针把它收编走之后后一个探针的目录变成空的。
    (_books / "register.txt").write_text("探针文献。\n", encoding="utf-8")
    # 2026-11-21 起非 dry 档按用户声明核（fail-closed：没点名的不许入库）：
    # 这一条探针要见证 `search.ingest_local` 的成功支，所以把 books_probe/ 声明成用户点名的。
    (store.root / "RELIABLE-REFERENCES.json").write_text(
        json.dumps({"paths": ["books_probe/"], "verbatim": "books_probe/ 里都是可靠参考文献"},
                   ensure_ascii=False),
        encoding="utf-8")
    _acceptance = store.root / "out" / "package" / "ACCEPTANCE.md"
    _acceptance.parent.mkdir(parents=True, exist_ok=True)
    _acceptance.write_text(
        "# 最终验收：P1–P11 逐条读数\n\n结论：**全部成立**（1/1）\n\n"
        "| 判据 | 名称 | 结论 | 读数 |\n|---|---|---|---|\n"
        "| P1 | 真实检索 | 成立 | 夹具读数（探针用的假表） |\n",
        encoding="utf-8")
    # `doc.paper_compile` 要一个真有正文、且真的编得出 PDF 的项目根：正文与假引擎
    # 都从 `paperfixture` 现造（造法只留一份，理由见那个模块的 docstring）。
    # 引擎走 `papercompile.ENGINE_ENV` 注入 —— 与 `FX.use_engine` 同一个键；
    # `monkeypatch` 在夹具结束时原样还回去，所以假引擎不会泄漏到别的测试文件。
    # 为什么必须真的编一遍：`MAX_SKIPPED = 0` 的依据是"每个工具都走到成功支"，
    # 而走不到成功支的探针压根没回答"实现到底给不给这些键"（同 `_seed` 那条纪律）。
    _paper_root = store.root / PAPER_PROJECT
    FX.write_paper(_paper_root, MAPPING_TEX)
    # `doc.write_mapping` 那一行指向的包内文件（`file` 的相对根就是论文包）：
    # 它必须真的在盘上，否则判据会是 `mapping_file_missing`（"没查成"，不是成功支）。
    _row_file = (_paper_root / "out" / "package" / MAPPING_ROW_FILE)
    _row_file.parent.mkdir(parents=True, exist_ok=True)
    _row_file.write_text("The probe enumerates the first 64 periods.\n", encoding="utf-8")
    # 文本完整性审计的探针目标（2026-10-30）：见 `_write_integrity_probe` 的 docstring
    # （为什么现造一份、而不是去扫上面那些既有文件）。
    _write_integrity_probe(store.root)
    monkeypatch.setenv(PC.ENGINE_ENV, str(FX.fake_engine(_paper_root / "_engine")))

    # 检索侧：provider 构造与探测函数都换成桩，下载器也不联网。
    # 三个 patch 都必须打在模块前缀所指的那个对象上：
    # `search_tools` 里 provider 工厂是 `P.build_providers`、下载器是
    # `F.default_downloader`（`from .. import providers as P` / `fetch as F`）。
    # 打在 `ST` 自己的属性上会 `AttributeError`；打错对象则更糟 ——
    # 会变成一次真实网络请求，而测试照样绿。
    monkeypatch.setattr(ST.P, "build_providers", lambda names, **kw: [_StubProvider()])  # noqa: ARG005
    monkeypatch.setattr(
        ST,
        "_probe_network_provider",
        lambda name, timeout=8.0: {  # noqa: ARG005
            "available": True,
            "status": "probed_ok",
            "reason": "桩：不联网",
            "latency_s": 0.0,
            "evidence": "stub",
        },
    )
    monkeypatch.setattr(ST.F, "default_downloader", lambda cfg: _StubDownloader())  # noqa: ARG005

    # OCR 侧：默认后端换成桩（否则 `ocr.backends` 会真的 mkdir ~/.EasyOCR 并 import easyocr，
    # 而本机 torchvision/numpy 版本冲突会让它抛异常 —— 那是环境问题，不是判据要测的东西）。
    monkeypatch.setattr(OT, "EasyOcrBackend", _StubOcrBackend)
    monkeypatch.setattr(OT, "PytesseractBackend", _StubOcrBackend)

    built = build_registry(store=store, workspace_root=store.root, roles=tuple(ROLES)).registry
    # 见 `_RoleGateBypassedRegistry` 的 docstring：本文件要逐个工具跑，跨每个角色面。
    # 用 `__class__` 就地换类（而不是重新逐条注册）是为了让这张表与
    # `build_registry` 的产物逐字节同源 —— 连 `default_budget` 那些装配期属性都不动。
    built.__class__ = _RoleGateBypassedRegistry
    reg = built
    # 铺前置用的钩子要能写台账（`_seed_a_proof_statement`）：注册表自己不持 store
    # （工具是闭包，store 绑在闭包里），所以把这一趟的 store 挂在探针注册表上 ——
    # 只给本文件的前置钩子用，生产路径不看这一格。
    reg.probe_store = store
    assert reg.bound_role is None
    assert _every_tool_has_a_role(reg) == [], (
        f"这些工具不属于任何角色（声明缺失，不是权限问题）：{_every_tool_has_a_role(reg)}"
    )
    # 先立一个攻坚计划：`attack.status` / `attack.step` 只有计划存在时才走「查到了」
    # 那一支（不存在时它们照样 ok=True，但只有 checked/plan_id/reason 三个键 —— 那不是主路径）。
    bootstrap = reg.call("attack.create_plan", problem="P", problem_key="pk", budget=BUDGET)
    assert bootstrap.ok, bootstrap.error
    # 探针表里那两条按"刚立的那个计划"取参数：计划号是分配出来的（当前宽度六位），
    # 写死四位会让它们落到"查不到"那一支（返回只有 checked/plan_id/reason）⇒ 声明与实返对不上。
    # `create_plan` 的 data 是一个字典（含 created/plan_id/…）⇒ 从这里取号。
    got = bootstrap.data if isinstance(bootstrap.data, dict) else {}
    _ALLOCATED["plan_id"] = str(got.get("plan_id") or "")
    # 2026-11-27（CEDT-OWN）：`analysis.edit_report` 的探针要一份自己交过的报告
    # —— 现在造一份，把号留给 `tool_params()`（它在 `observations` 开头一次性取值，
    # 所以号必须在这之前就绪，与 `plan_id` 同一条理由）。
    seeded = reg.call("analysis.register_report", role="C", kind="paths",
                      summary="探针：编辑入口的靶子",
                      markdown="# 探针\n\n这是待改的那一份正文。\n",
                      payload={"probe": "before"})
    if seeded.ok and isinstance(seeded.data, dict):
        _ALLOCATED["edit_report_id"] = str(seeded.data.get("report_id") or "")
    return reg

@pytest.fixture
def observations(registry: ToolRegistry) -> dict[str, Observation]:
    """对 全部工具各调一次，记录观测结果。

    调用顺序 = 非破坏性工具在前、破坏性工具在后（见 `MUTATING_LAST`）。
    """
    params = tool_params()
    order = [n for n in registry.names() if n not in MUTATING_LAST]
    order += [n for n in registry.names() if n in MUTATING_LAST]
    out: dict[str, Observation] = {}
    # `conductor.ensure_project` 会写盘：给它一个临时落点，探针绝不碰真实数据面
    # （`D:\Incubator\projects` 是运行数据面，245 MB，已在 .gitignore 里排除）。
    tmp_projects = Path(tempfile.mkdtemp(prefix="probe-projects-"))
    # S6-b：工具调用也带"我是谁"（生产路径里是 `AgentLoop._do_tool` 的 `calling_as`）。
    # 探针这一层照做 —— `conductor.escalate` / `conductor.guide` 的身份与收件人都靠这一格；
    # 2026-11-16 起广播工具已退场，但同一条挂点还在用。
    #
    # 2026-10-19：`parent_task_id` / `session_root` / `sid` 三格也是同一条理由 ——
    # `conductor.escalate` 要"我的召唤者是谁"与"留言落进哪个会话"，缺任何一格它都会
    # 走受控拒绝（`not_caller` / `no_session`），而那条支的 data 是 None ⇒ 键集合拿不到。
    # 只在这一处挂父：别的工具的声明与行为都不读这三格。
    with calling_as("t-probe", "M", parent_task_id="t-probe-parent", parent_role="M",
                    session_root=str(registry.default_spill_root or tmp_path),
                    sid="probe"):
        for name in order:
            kw = dict(params.get(name, {}))
            if name == "conductor.ensure_project":
                kw["projects_dir"] = str(tmp_projects)
            # 前置：有的工具的判据要求先跑另一个工具（`fs.edit` 的"读后写"闸，
            # 业主 2026-10-10 裁定 9甲）。这不是取巧 —— 真实循环里模型也必须先读后改。
            pre = _PREREQS.get(name)
            if pre is not None:
                if callable(pre):
                    # 直接铺前置（不是一次工具调用）：见 `_seed_a_proof_statement` 的理由。
                    pre(registry)
                else:
                    registry.call(pre[0], **dict(pre[1]))
            if name == "manuscripts.adopt_claim":
                # 这件只挂给 B/E/F，而观测夹具的默认身份是 M；它要在成功支上被观测，
                # 所以这一件按 B 的身份真跑一次（族界仍由写口判）。
                with calling_as("t-probe", "B"):
                    res = registry.call(name, role="B", **kw)
            else:
                res = registry.call(name, **kw)
            out[name] = Observation(name, res.ok, res.meta.get("kind"), res.error, res.data,
                                    dict(res.meta))
    return out


# ---------------------------------------------------------------- 判据的「判据」
#
# 这两条与真实用例里的断言逐字同形，抽出来是为了让负控能直接打在它们上
# （负控若不经过同一条判据，就证明不了那条判据会红）。


def _machine_readable_violation(returns: str) -> str | None:
    """返回违反「机器可读」的理由；合规返回 None。

    走 `shared_declaration.parse_declared_keys`（模块属性）而不是本文件 import
    进来的那个名字：负控把模块属性折成两态之后，这里必须跟着变，否则那条负控
    证明的是「别的某个函数没读状态」而不是「门依赖三态入口」。
    """
    _, status = shared_declaration.parse_declared_keys(returns)
    if status == "parsed":
        return None
    return f"状态={status!r}（需要一个能被机器读出的键集合）"


def _declared_minus_actual(returns: str, obs: Observation) -> set[str] | None:
    """`declared - actual`：声明了、但实现没给的那些键（同样走模块属性）。

    `None` 表示判不了（返回的 data 不是 dict ⇒ 键集合根本拿不到）。

    这里曾经写成 `if actual is None: return set()` —— 把"拿不到键集合"（判不了）
    折叠成了"没有缺键"（判过了、没问题），`∅ − ∅ = ∅` 那种纸面通过正是这么来的
    （`G-21`）。而且因为 `None` 与 `set()` 都是 falsy，调用点的 `if missing:` 也分不出来。
    三态纪律：判不了必须能被调用方看见，不许与"没问题"同形。
    """
    actual = obs.keys
    if actual is None:
        return None
    return shared_declaration.declared_keys(returns) - actual


#: 只在「循环路径」上产出的声明键（其余声明键仍由阻塞档那一次调用逐格核）。
#:
#: 为什么需要这一格：`conductor.summon_many` 有两条入口（见
#: `tools/conductor_tools.py::conductor_summon_many` 的 docstring）—— 工具体那条
#: 阻塞到全部落定，而 `preempted` / `dispatched` / `running` 是「本步只等到
#: `CHILD_STEP_WAIT_SEC` 就返场」那一档才有的读数。`returns=` 自己逐字写明了这件事
#: （「循环里调它时另带三格（只加不减）」）。所以那三格在阻塞档的观测上缺席
#: 不是「声明了却没给」，而是「要给的是另一条路径」。
#: 处置口径（2026-11-02）：通用子集判据仍逐格核其余声明键，这三格从那一份观测里
#: 扣掉；同一份 `_declared_minus_actual` 在循环路径的观测上再核一遍
#: （`test_the_loop_path_returns_the_conditional_keys_it_declares`）——
#: 于是每一条声明都仍然见过一次实跑，只是取样路径不同。这不是放宽：
#: 删掉这三行登记，通用判据立刻会报"声明了但实现没给"。
CONDITIONAL_KEYS: dict[str, frozenset[str]] = {
    "conductor.summon_many": frozenset({"preempted", "dispatched", "running"}),
    # 2026-11-04：`attack.step` 的这三格只在 `agent_f/step.py:445-448` 的
    # `if deploy.get("v_sign")` 那一支产出 —— 即「这一轮真的拿到 / 回读到 V 的签」。
    # 探针那一次调用走的是「计划里没有可推进的子目标」那一档（`attack.create_plan`
    # 的探针参数不给 `subgoals`），必然看不到它们；而把这三格从 `returns=` 里删掉
    # 会让模型不知道这一格存在（`agent_skills.py:2201-2202` 正教它读这三格）。
    # 取样路径见 `test_the_proof_path_returns_the_conditional_v_sign_keys`（把
    # `_deploy` 打桩成「这一轮拿到签」，其余走同一条 `out` 装配）。
    "attack.step": frozenset({"v_sign", "delivery_state", "delivery_label"}),
    # 2026-11-04：`doc.mapping_cells` 的 `problems` 是「逐格的问题」清单，`ok=True` 那一支
    # 它必然是空数组 ⇒ `cell` / `why` 两格在主路径那次观测上永远观察不到。它们只在
    # `ok=False`（这一行不全 / 表里没有这一行）那一支产出，而那一支的 `data` 是 `None`
    # （`fail(...)` 把逐格读数放在 meta 里）⇒ 由
    # `test_the_incomplete_path_returns_the_problem_cells_it_declares` 单独取样。
    # 这不是放宽：主路径那次观测仍逐格核其余声明键，两条路子合起来每条声明都见过一次实跑。
    "doc.mapping_cells": frozenset({"cell", "why"}),
    # 2026-11-19（FIXBATCH ①）：`lit.stage_reject` 有两形 —— 单槽形（`slot=`，探针走的就是
    # 这一支：七格）与批量形（`slots=[…]`：`slots` / `count` / `rejected[]` / `refused[]`，
    # 其中 `refused[]` 的元素带 `why` / `code`）。批量形那一次调用的入参与单槽形不同，
    # 探针只喂得进一种，所以这六格按"另一条取样路径"核：
    # `test_the_batch_path_returns_the_conditional_reject_keys`（真的带一条有效槽 +
    # 一条无效槽，`refused[]` 因此非空）。这不是放宽：删掉这六格登记，
    # `test_declared_keys_are_a_subset_of_what_the_handler_actually_returns` 立刻会报
    # "声明了但实现没给"。
    "lit.stage_reject": frozenset({"slots", "count", "rejected", "refused", "why", "code"}),
    # 2026-11-22（LEDGER-RETURNS-FIX ②）：`doc.compose_claim` 的 `status` / `allowed_use`
    # 不是「调用方给了才透出」，是由 `evidence_kind` 派生的：
    # `proof ⇒ status='证'`；`cross_check ⇒ status='验' + allowed_use='Remark only'`。
    # 探针走的是 `heuristic` 那一档（不派生）⇒ 这两格在主路径观测上必然缺席。改前声明
    # 一个字没提它们，而它们正是 G14 降级闸（`gates.py` 读 `documents.claims[*].status`
    # / `allowed_use`）与 `agent_g.hard_to_prove` 读的两格 ⇒ 模型不知道它们存在。
    # 取样路径：`test_the_derived_branch_returns_the_keys_compose_claim_declares`
    # （真跑 cross_check 与 proof 两支）。删掉这行登记，通用子集判据立刻报「声明了没给」。
    "doc.compose_claim": frozenset({"status", "allowed_use"}),
    # 2026-11-22（LEDGER-RETURNS-FIX ③）：`attack.pick_next_subgoal` 的 `kind` 只在
    # 「状态不在词表」那一支产出（`unknown_subgoal_status`）。探针喂的是词表内状态
    # （走成功支）⇒ 主路径观测必然看不到它。而它是模型区分「输入写错」与「确实没有
    # 待办」的唯一凭据（`tests/test_attack_subgoal_status_vocab.py` 钉着那一支）。
    # 取样路径：`test_the_unknown_status_branch_returns_the_kind_pick_next_declares`。
    "attack.pick_next_subgoal": frozenset({"kind"}),
}


class _PreemptedBatch:
    """一个「本步还没等完」的派活句柄：只实现 `_do_summon_many` 读的那几个方法。"""

    def __init__(self, task_ids: tuple[str, ...]) -> None:
        self._ids = tuple(task_ids)

    def done(self) -> bool:
        """还没全落定 ⇒ `_do_summon_many` 走 `preempted` 那一支。"""
        return False

    def settled_by_index(self) -> dict[int, object]:
        """这一小段里一条都没回来。"""
        return {}

    def dispatched(self) -> list[dict]:
        """句柄已经放出去的那几条（带 `task_id`）。"""
        return [{"index": i, "task_id": tid} for i, tid in enumerate(self._ids)]

    def running(self) -> list[str]:
        """还在跑的编号（`_children_running` 从这一格读数）。"""
        return list(self._ids)

    def wait_any(self, timeout: float) -> bool:  # noqa: ARG002
        """等一小段就返场（不睡觉：`_wait_for_children` 到点用 `slice` 收）。"""
        return True


class _PreemptingConductor:
    """`run_plan` 的替身：只认可抢占那一档，并把「还没落定」的句柄交回来。"""

    def __init__(self, task_ids: tuple[str, ...]) -> None:
        from agentflow.policy import Policy

        self.policy = Policy()
        self._batch = _PreemptedBatch(task_ids)
        self.calls: list = []

    def run_plan(self, calls, token=None, preemptible=False):  # noqa: ANN001, ARG002
        """循环路径按 `preemptible=True` 调它；别的档不是本条探针的对象。"""
        assert preemptible is True, "这条探针要的是循环里的可抢占那一档"
        self.calls = list(calls)
        return self._batch


def _loop_path_summon_many_data() -> dict:
    """按「循环路径」取样 `conductor.summon_many`：强制走到可抢占那一支。

    为什么不是直接 `registry.call(...)`：那走的是工具体（阻塞档），三格条件键属于
    另一条入口。这里起一个最小的 `AgentLoop`（`auto_secretary=False`，registry/seam
    都用不上），把 conductor 的 `run_plan` 换成"交回一个还没落定的句柄"的替身，
    于是 `_do_summon_many_tool` 真的走到 `preempted` 那一支 —— 不靠睡多久、
    不靠子代理真的跑起来，读数因此是确定的。

    等待压到 0.02s：`_wait_for_children` 到点就以 `slice` 返场（它与真机同一个
    返场点，只是不睡）。
    """
    from agentflow import agent_loop as AL

    ids = ("t-000001", "t-000002")
    cond = _PreemptingConductor(ids)
    root = Path(tempfile.mkdtemp(prefix="summon-many-loop-"))
    loop = AL.AgentLoop(
        role="M", session_root=root, registry=None, seam=None, conductor=cond,
        store=None, sid="probe", auto_secretary=False, workspace_root=str(root),
    )
    loop.my_task_id = "t-000009"
    loop.child_step_wait_sec = 0.02
    out = loop._do_summon_many_tool({
        "targets": [{"target_role": "C", "task": f"第 {i} 件活", "instance": str(i)}
                    for i in (1, 2)],
        "why": "探针：只验循环路径的键集合",
    })
    assert out.get("ok") is True, out
    data = out.get("data")
    assert isinstance(data, dict), out
    return dict(data)


# ---------------------------------------------------------------- 1) 反真空门


def test_registry_ships_exactly_the_expected_number_of_tools(registry: ToolRegistry) -> None:
    """名册规模写死：新增/删除工具必须显式改这里（否则新工具会从门下面溜走）。"""
    assert len(registry) == TOOL_COUNT, (
        f"工具数变成了 {len(registry)}（预期 {TOOL_COUNT}）。"
        "新增工具时请同步：本文件的 tool_params()、MUTATING_LAST，以及这条常量。"
    )
    assert set(registry.names()) == set(tool_params()), "有工具没有探针参数，或探针参数里有已删的工具"


def test_every_tool_returns_declaration_is_machine_readable(registry: ToolRegistry) -> None:
    """反真空：全部工具逐个，`returns=` 必须能被机器读出键集合。

    放行条件只有一个：工具在 `NO_KEY_SET_EXEMPTIONS` 里（每条带「为什么没有键集合」）。
    失败信息带上原始 `returns=` 字符串 —— 否则人不知道该改什么。

    为什么必须有这条：下游判据是 ``declared - actual == set()``，而空集永远是子集。
    一份抽不出键的声明会让那条判据静默地什么都不检查 —— 本轮（2026-10-13）实测 36/55（65%）
    的工具处于这个状态，「docstring 与实现一致」这条结论在它们身上从未被执行。
    """
    bad: list[str] = []
    exempted: set[str] = set()
    for name in registry.names():
        returns = registry.get(name).returns or ""
        reason = _machine_readable_violation(returns)
        if reason is None:
            continue
        if name in NO_KEY_SET_EXEMPTIONS:
            exempted.add(name)
            continue
        bad.append(f"  {name}\n      returns={returns!r}\n      问题：{reason}")
    assert not bad, (
        "以下工具的 returns= 抽不出键集合，因此『声明 vs 实现』这条判据在它们身上**真空通过**。\n"
        "请改写成合规写法（单引号键 + 花括号 + 嵌套列表用 [{...}]），键名从实现里读出来；"
        "确实没有键集合的（标量/行对象）请写进 NO_KEY_SET_EXEMPTIONS 并给出理由：\n" + "\n".join(bad)
    )
    # 豁免清单不能是「写了就完事」：每一条都必须在册，且真的是抽不出键的那一类
    # （防「顺手把好工具也豁免掉」这种把门改宽的做法）。
    assert exempted == set(NO_KEY_SET_EXEMPTIONS), (
        "豁免清单与实际豁免的工具不一致："
        f"清单里多出的 {sorted(set(NO_KEY_SET_EXEMPTIONS) - exempted)}（它们其实能抽出键 ⇒ 不该豁免）；"
        f"实际豁免但清单没写的 {sorted(exempted - set(NO_KEY_SET_EXEMPTIONS))}"
    )
    assert exempted <= set(registry.names()), "豁免清单里有不存在的工具（清单会腐烂）"


def test_negative_control_the_gate_turns_red_on_a_declaration_it_cannot_parse(registry: ToolRegistry) -> None:
    """负控：把 `returns=` 换回不带引号的写法 ⇒ 反真空门必须红。

    这是最要命的一条负控：`fs.move` 的真实声明曾经是 ``data={src, dst}。``，
    它抽出空集，于是下游「声明 ⊆ 实现」这条断言永远是绿的。
    本用例证明新的门对这种写法会给出违反理由（而不是「没抽到就跳过」）。
    """
    old_style = "data={src, dst}。"  # 改动前的原文，逐字保留
    assert declared_keys(old_style) == set(), "夹具本身要能复现『空集』这个前提"
    assert _machine_readable_violation(old_style) is not None, "不带引号的声明被判成机器可读 ⇒ 门是橡皮图章"
    # 而合规写法必须过（否则这道门就成了「永远拒绝」）
    assert _machine_readable_violation(registry.get("fs.move").returns) is None, registry.get("fs.move").returns


def test_negative_control_folding_unparseable_into_parsed_makes_the_gate_red(
    registry: ToolRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    """负控：把 `unparseable` 折成 `parsed` + 空集 ⇒ 反真空门必须红。

    这个折叠正是旧 `declared_keys` 的形态：它只返回一个集合，于是「抽不到」与
    「没有键」在下游长得一模一样。本用例把三态入口打回两态，证明门确实依赖那个状态
    —— 换句话说，证明「三态纪律」不是一句装饰。

    打桩打在模块属性上（而不是本文件 import 进来的名字）：真实用例调的是
    `test_tools_audit_fixes.parse_declared_keys`。所以这里直接读模块属性。
    """
    import test_tools_audit_fixes as shared

    old_style = "data={src, dst}。"  # `fs.move` 改动前的原文
    # ---- 折叠前：门必须判出违反（这正是「反真空」的形态）
    assert shared.parse_declared_keys(old_style) == (set(), "unparseable")
    assert _machine_readable_violation(old_style) is not None, "门对不可解析的声明必须是红的"

    real = shared.parse_declared_keys  # 先把真实现抓在闭包里，避免自我递归

    def two_state(returns: str) -> tuple[set[str], str]:
        keys, _status = real(returns)
        return keys, "parsed"  # ← 把「没抽到」折叠成「parsed」，空集照样往下走

    shared.parse_declared_keys = two_state  # type: ignore[assignment]
    try:
        assert shared.parse_declared_keys(old_style) == (set(), "parsed"), "夹具：折叠后必须是 空集 + parsed"
        # ---- 折叠后：门变绿了。这就是缺陷本身：空集在下游是真空通过。
        # （`_machine_readable_violation` 里调用的是模块属性，所以它看到的是折叠版。）
        assert _machine_readable_violation(old_style) is None, (
            "折叠成两态之后门却仍然是红的 ⇒ 本负控证明不了任何事（门本来就没读那个状态）"
        )
    finally:
        shared.parse_declared_keys = real  # type: ignore[assignment]
    # ---- 还原：同一份声明必须重新被判为 red（证明上面的绿是折叠造成的）
    assert shared.parse_declared_keys(old_style) == (set(), "unparseable")
    assert _machine_readable_violation(old_style) is not None


# ---------------------------------------------------------------- 2) 子集判据（全部 55 个）


def test_declared_keys_are_a_subset_of_what_the_handler_actually_returns(
    registry: ToolRegistry, observations: dict[str, Observation]
) -> None:
    """全部工具：`declared - set(实际 data)` 必须为空。三态：`ok=False` 怎么办：有些工具会因为缺前置数据而失败（`ok=False`）。这类调用必须与「查了、结果不一致」
    分开：`ok=False` ⇒ 跳过键比对，但记下来（它既不是「一致」也不是「不一致」）；* `ok=True` 且 data 是对象 ⇒ 做比对。不许把「工具跑不起来」当成「一致」—— 那正是本项目反复踩过的坑（「没检查」
    被读成「检查过了没问题」）。因此末尾还要断言被跳过的工具数 ≤ MAX_SKIPPED。`MAX_SKIPPED = 0` 的依据：本文件的
    `_seed()` 铺齐了每个工具需要的前置数据（概念/关系/文献/正文/稿件/研究问题/实验行），联网工具用桩注入，`verify.run_experiment` 有真的探针脚本 ⇒ 全部工具都走到 ok 分支。
    把它改成非零之前，请先在测试输出里逐条说明「哪个工具为什么跑不起来」。本判据只抓「声明了却没给」（见 `SUBSET_CHECK_SCOPE`），抓不到「给了却没声明」。`ok=False` 与「豁免的工具」
    是两种不同的"没法比对"：`ok=False` ⇒ 工具没查成 ⇒ 计入 `skipped`（末尾断言其数量 ≤ MAX_SKIPPED）；* 声明在 `NO_KEY_SET_EXEMPTIONS` 里（data
    是标量/行对象）⇒ 查成了，只是没有键集合可比 ⇒ 不计入 skipped（它有自己的一条负控`test_negative_control_an_exempted_tool_is_still_probed_for_real`
    盯着它的行为）。但豁免 ≠ 免检：`ok=True` 是硬要求 —— 一个标量工具若连跑都跑不起来，照样要红。`MAX_SKIPPED = 0` 的依据：本文件的
    `_seed()` 铺齐了每个工具需要的前置数据（概念/关系/文献/正文/稿件/审校发现/研究问题/实验行），联网工具用桩注入，`verify.run_experiment` 有真的探针脚本，`ocr.run` 给的是真图片
    ⇒ 全部工具都走到 ok 分支。把它改成非零之前，请先在测试输出里逐条说明「哪个工具为什么跑不起来」。
    """
    mismatches: list[str] = []
    skipped: list[str] = []
    exempted_not_ok: list[str] = []
    for name in registry.names():
        obs = observations[name]
        spec = registry.get(name)
        if name in NO_KEY_SET_EXEMPTIONS:
            if not obs.ok:
                exempted_not_ok.append(
                    f"  {name}（豁免的是键集合，不是行为）ok=False kind={obs.kind} error={(obs.error or '')[:80]}"
                )
            continue
        if not obs.comparable:
            skipped.append(f"  {name}（ok={obs.ok} kind={obs.kind} error={(obs.error or '')[:80]}）")
            continue
        missing = _declared_minus_actual(spec.returns, obs)
        if missing is None:
            # 三态：走到这里说明 `obs.comparable` 说是"可比"、而键集合却拿不到 ——
            # 判据自己矛盾了。显式失败，别让它因为 `None` 是 falsy 而被读成"没有缺键"。
            raise AssertionError(
                f"{name}: `comparable` 为真但 data 不是 dict ⇒ 判据自相矛盾（`G-21`），"
                "不许把它读成『一致』"
            )
        # 条件键（只在循环路径产出的那几格）从这一次观测里扣掉，改由下面那条
        # 循环路径的用例逐格核 —— 每一条声明仍然见过一次实跑，只是取样路径不同。
        missing -= CONDITIONAL_KEYS.get(name, frozenset())
        if missing:
            mismatches.append(
                f"  {name}\n      声明了但实现没给：{sorted(missing)}\n"
                f"      returns={spec.returns!r}\n"
                f"      实际 data 键：{sorted(obs.keys or [])}"
            )
    assert not mismatches, "以下工具『声明了一套、返回另一套』：\n" + "\n".join(mismatches)
    assert not exempted_not_ok, "以下工具在豁免清单里，但**这一次调用没成功**（豁免 ≠ 免检）：\n" + "\n".join(
        exempted_not_ok
    )
    assert len(skipped) <= MAX_SKIPPED, (
        f"{len(skipped)} 个工具没跑起来（上限 {MAX_SKIPPED}）—— ok=False **不是**『一致』，"
        "它只是『没查成』。请补齐前置数据或按需调整 tool_params()：\n" + "\n".join(skipped)
    )


def test_the_loop_path_returns_the_conditional_keys_it_declares(
    registry: ToolRegistry, observations: dict[str, Observation]
) -> None:
    """条件键按「循环路径」取样：`preempted` / `dispatched` / `running` 三格真的在。

    这条补的是上一条的取样口径（见 `CONDITIONAL_KEYS` 的注释）：那三格只在
    `_do_summon_many_tool`（循环里的可抢占档）产出，阻塞档那次调用必然看不到它们。
    扣掉它们之后，其余声明键仍由 `observations` 里那一次真实调用逐格核 —— 所以
    两条路子合起来，`returns=` 里的每一条都仍然有过一次"实现真给了"的读数；
    这三格不是被删掉，而是换了一条能产出它们的路径来核。

    读数的另一半同样是判据：`preempted is True`、两个清单各两条编号 ——
    三格若是空壳（`False` / `[]`），"声明 ⊆ 实跑"照样成立而承诺的东西没发生。
    """
    name = "conductor.summon_many"
    data = _loop_path_summon_many_data()
    for key in sorted(CONDITIONAL_KEYS[name]):
        assert key in data, (f"声明里承诺的 `{key}` 在循环路径上也没出现", sorted(data))
    assert data["preempted"] is True, data
    assert data["dispatched"] == ["t-000001", "t-000002"], data
    assert data["running"] == ["t-000001", "t-000002"], data
    # 阻塞档那一次观测必须仍然是"其余声明键一条不缺"（否则这条只是把缺口挪走了）。
    blocking = observations[name]
    assert blocking.comparable, (blocking.ok, blocking.kind, blocking.error)
    rest = shared_declaration.declared_keys(registry.get(name).returns) - CONDITIONAL_KEYS[name]
    assert not (rest - (blocking.keys or set())), (
        "其余声明键在阻塞档上缺席了 —— 条件键的登记不该顺带放过任何一条：",
        sorted(rest - (blocking.keys or set())),
    )


def _batch_reject_data(registry: ToolRegistry) -> dict:
    """按批量形取样 `lit.stage_reject`：一条有效槽 + 一条无效槽。

    为什么必须带那条无效槽：`refused[]` 是"无效 / 已判过的槽位逐条点名"那一格，
    只喂有效槽时它恒为 `[]`，元素里的 `why` / `code` 两格就永远观察不到 ——
    而它们正是"混合批次不许整体失败"这条承诺的读数。
    """
    added = registry.call("lit.stage_add", request_id="r-000901",
                          entries=[{"title": "批量判拒取样", "doi": "10.9101/fixbatch",
                                    "provider": "stub", "year": 2026, "type_code": "J",
                                    "relevance": "取样：只验批量形的键集合"}])
    assert added.ok, added.error
    slot = str(added.data["staged"][0]["slot"])
    res = registry.call("lit.stage_reject", slots=[slot, "999998"],
                        reason_code="rejected_off_topic", note="取样：批量形")
    assert res.ok, (res.meta.get("kind"), res.error)
    return dict(res.data)


def test_the_batch_path_returns_the_conditional_reject_keys(
    registry: ToolRegistry, observations: dict[str, Observation]
) -> None:
    """批量形那六格按「一次判拒多个槽位」取样：真的都在，且读数不是空壳。

    补的是 `test_declared_keys_are_a_subset_of_what_the_handler_actually_returns` 的
    取样口径（见 `CONDITIONAL_KEYS` 的第三条）：探针一次只喂得进一种目标形，
    所以批量形的六格换一条路径来核 —— 扣掉它们之后，其余声明键仍由探针那次
    真调用逐格核；两条路子合起来，`returns=` 里每一条都仍然有过一次"实现真给了"。

    读数的另一半同样是判据：`count==1`（无效那条不许算成落盘）、`refused` 恰好一条
    且点名那条无效槽 —— 六格若是空壳（`0` / `[]`），"声明 ⊆ 实跑"照样成立而承诺的
    事情没发生。
    """
    name = "lit.stage_reject"
    data = _batch_reject_data(registry)
    # 六格里四格在顶层、两格（`why` / `code`）在 `refused[]` 的元素上 —— 声明是"任意嵌套层
    # 取并集"，所以登记表也只记那六格；但"真的在"必须逐层看，不能拿顶层 `in` 蒙过去。
    top = {"slots", "count", "rejected", "refused"}
    nested = CONDITIONAL_KEYS[name] - top
    assert top | nested == set(CONDITIONAL_KEYS[name])
    for key in sorted(top):
        assert key in data, (f"声明里承诺的 `{key}` 在批量形上也没出现", sorted(data))
    for key in sorted(nested):
        assert key in data["refused"][0], (
            f"声明里承诺的 `{key}` 在 `refused[]` 的元素上没出现", data["refused"])
    assert data["count"] == 1, data
    assert len(data["rejected"]) == 1 and data["rejected"][0]["status"] == "rejected", data
    assert len(data["refused"]) == 1 and data["refused"][0]["slot"] == "999998", data
    assert data["refused"][0]["code"] == "unknown_slot", data["refused"]
    assert str(data["refused"][0]["why"]).strip(), data["refused"]
    # 单槽形那一次观测必须仍然是"其余声明键一条不缺"（否则这条只是把缺口挪走了）。
    blocking = observations[name]
    assert blocking.comparable, (blocking.ok, blocking.kind, blocking.error)
    rest = shared_declaration.declared_keys(registry.get(name).returns) - CONDITIONAL_KEYS[name]
    assert not (rest - (blocking.keys or set())), (
        "其余声明键在单槽形上缺席了 —— 批量形的登记不该顺带放过任何一条：",
        sorted(rest - (blocking.keys or set())),
    )


def test_the_proof_path_returns_the_conditional_v_sign_keys(
    registry: ToolRegistry, observations: dict[str, Observation],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """条件键按「这一轮拿到 V 的签」那一支取样：`v_sign` / `delivery_state` /
    `delivery_label` 三格真的在。

    这条补的是上一条同类口径（见 `CONDITIONAL_KEYS` 的第二条）：那三格只在
    `agent_f/step.py:445-448` 的 `if deploy.get("v_sign")` 那一支产出，而探针那一次
    `attack.step` 调用落在「计划里没有可推进的子目标」那一档（`attack.create_plan` 的
    探针参数不给 `subgoals`）⇒ 阻塞档那次观测必然看不到它们。扣掉三格之后，其余声明键
    仍由 `observations` 里那一次真实调用逐格核 —— 两条路子合起来，`returns=` 里的每一条
    都仍然有过一次"实现真给了"的读数。

    取样路径是同一条写入路径（`step()` 末尾那份 `out` 的装配），只把「分派」这一层
    打桩成「这一轮拿到签」（`_deploy` 是 `step` 唯一的分派接缝）：这不是绕开实现，
    而是把那条分支的输入造出来 —— 否则那三行在测试里永远不会被执行。

    读数的另一半同样是判据：三格若是空壳（`{}` / `""`），"声明 ⊆ 实跑"照样成立而
    承诺的东西没发生。
    """
    from agentflow.agent_f.core import AgentF

    def fake_deploy(self, sg, *, plan):  # noqa: ANN001, ARG001 - 替身只用参数名对齐
        return {"action": "proof", "outcome": "progress",
                "detail": "桩：这一轮拿到 V 的签（三格按实现的形状给）",
                "v_sign": {"submitted": True, "skipped": False,
                           "reading": {"state": "signed", "label": "已签"}},
                "delivery_state": "signed", "delivery_label": "已签"}

    monkeypatch.setattr(AgentF, "_deploy", fake_deploy)
    with calling_as("t-probe", "M"):
        made = registry.call(
            "attack.create_plan", problem="P-vsign", problem_key="pk-vsign",
            subgoals=[{"sid": "s1", "text": "把命题 P-vsign 证掉", "owner": "F",
                       # `testable` 是花钱闸的入口条件（`create_plan` 拒收没有可检验
                       # 形式的子目标：`subgoal_without_testable`），不是这条用例的读数。
                       "testable": "盘上出现 manuscripts/F/f-proof-*.md，且 V 判「成立」"}],
            budget=dict(BUDGET))
        assert made.ok, (made.meta.get("kind"), made.error)
        plan_id = made.data["plan_id"]
        res = registry.call("attack.step", plan_id=plan_id)
    assert res.ok, (res.meta.get("kind"), res.error)

    for key in sorted(CONDITIONAL_KEYS["attack.step"]):
        assert key in res.data, (f"声明里承诺的 `{key}` 在这一支上也没出现",
                                sorted(res.data))
    assert res.data["v_sign"]["submitted"] is True, res.data["v_sign"]
    assert res.data["delivery_state"] == "signed", res.data["delivery_state"]
    assert res.data["delivery_label"] == "已签", res.data["delivery_label"]

    # 阻塞档那一次观测必须仍然是"其余声明键一条不缺"（否则这条只是把缺口挪走了）。
    blocking = observations["attack.step"]
    assert blocking.comparable, (blocking.ok, blocking.kind, blocking.error)
    rest = (shared_declaration.declared_keys(registry.get("attack.step").returns)
            - CONDITIONAL_KEYS["attack.step"])
    assert not (rest - (blocking.keys or set())), (
        "其余声明键在阻塞档上缺席了 —— 条件键的登记不该顺带放过任何一条：",
        sorted(rest - (blocking.keys or set())),
    )


def test_the_incomplete_path_returns_the_problem_cells_it_declares(
    registry: ToolRegistry, observations: dict[str, Observation],
) -> None:
    """条件键按「这一行不全」那一支取样：`problems[].cell` / `why` 真的在。

    这条补的是上一条的取样口径（见 `CONDITIONAL_KEYS` 的第三条）：那两格只在
    `doc.mapping_cells` 判"这一行还有没取到的格 / 表里没有这一行"时产出，而成功支的
    `problems` 必然是空数组。取样给一个台账里没有的命题号 ⇒ 工具走受控的
    `mapping_cells_incomplete`（`ok=False`，逐格读数仍在 meta 里），于是两格被观察到。

    读数的另一半同样是判据：`checked` 必须是 `True`（那是"查过了、没有这一条"，不是
    "没查成"），`problems` 必须非空且每条都带 `cell` / `why` —— 三格若是空壳
    （`False` / `[]` / 缺键），"声明 ⊆ 实跑"照样成立而承诺的东西没发生。
    """
    name = "doc.mapping_cells"
    res = registry.call(name, project=MAPPING_CELLS_PROJECT, statement_id="9999")
    assert not res.ok, "台账里没有 9999 这一条，工具却回了 ok"
    assert res.meta.get("checked") is True, res.meta
    problems = res.meta.get("problems") or []
    assert problems, "这一支必须给出逐格问题清单（否则不是'没查到那一行'）"
    for item in problems:
        assert {"cell", "why"} <= set(item), item
    assert [str(item.get("cell")) for item in problems] == ["*"], (
        "整行/整表那一档的 `cell` 是 `*`（`papermapping.WHOLE_ROW_CELL`）：", problems)

    # 主路径那次观测必须仍然是"其余声明键一条不缺"（条件键的登记不许顺带放过别的）。
    blocking = observations[name]
    assert blocking.comparable, (blocking.ok, blocking.kind, blocking.error)
    rest = (shared_declaration.declared_keys(registry.get(name).returns)
            - CONDITIONAL_KEYS[name])
    assert not (rest - (blocking.keys or set())), (
        "其余声明键在成功支上缺席了 —— 条件键的登记不该顺带放过任何一条：",
        sorted(rest - (blocking.keys or set())))


def test_the_derived_branch_returns_the_keys_compose_claim_declares(
    registry: ToolRegistry, observations: dict[str, Observation],
) -> None:
    """条件键按「派生」那一支取样：`doc.compose_claim` 真的给出 `status` / `allowed_use`。

    这条补的是 `CONDITIONAL_KEYS` 的第四条（见那里的注释）：这两格不是「给了才写」，
    是 `evidence_kind` 一确定就由实现派生的 —— `proof ⇒ status='证'`、
    `cross_check ⇒ status='验' + allowed_use='Remark only'`。主路径探针走 `heuristic`
    （不派生），所以通用子集判据把它们从那一份观测里扣掉；这里换两条入参各真跑一次。

    读数的另一半同样是判据：值必须是那两档（"验" / "Remark only" / "证"），
    空壳（`""` / `None`）照样满足"声明 ⊆ 实跑"而承诺的东西没发生。
    `tests/test_g_hard_to_prove_is_never_written_as_a_theorem.py` 从消费侧钉着同一件事。
    """
    name = "doc.compose_claim"
    base = {"text": "p 群可解", "citations": ["lit:000001"], "section": "2"}
    cross = registry.call(name, evidence_kind="cross_check", **base)
    assert cross.ok, (cross.meta.get("kind"), cross.error)
    for key in sorted(CONDITIONAL_KEYS[name]):
        assert key in cross.data, (f"声明里承诺的 `{key}` 在派生支上也没出现",
                                   sorted(cross.data))
    assert cross.data["status"] == "验", cross.data["status"]
    assert cross.data["allowed_use"] == "Remark only", cross.data["allowed_use"]

    proof = registry.call(name, evidence_kind="proof", **base)
    assert proof.ok, (proof.meta.get("kind"), proof.error)
    assert proof.data["status"] == "证", proof.data["status"]

    # 主路径那次观测必须仍然是"其余声明键一条不缺"（条件键的登记不许顺带放过别的）。
    blocking = observations[name]
    assert blocking.comparable, (blocking.ok, blocking.kind, blocking.error)
    rest = (shared_declaration.declared_keys(registry.get(name).returns)
            - CONDITIONAL_KEYS[name])
    assert not (rest - (blocking.keys or set())), (
        "其余声明键在 heuristic 那一支上缺席了 —— 条件键的登记不该顺带放过任何一条：",
        sorted(rest - (blocking.keys or set())))


def test_the_unknown_status_branch_returns_the_kind_pick_next_declares(
    registry: ToolRegistry, observations: dict[str, Observation],
) -> None:
    """条件键按「状态不在词表」那一支取样：`kind` 真的在，且不是「没有待办」。

    这条补的是 `CONDITIONAL_KEYS` 的第五条：`kind` 只在词表校验失败那一支产出。
    三态纪律正是这一支存在的理由 —— 「输入写错」不许折成「确实没有可推进的子目标」，
    而模型能分辨这两件事的唯一读数就是这一格（`picked` 在两种情况下都是 `false`）。
    取样路径：喂一个词表外状态（`open`；词表见 `agentflow.schema.SUBGOAL_STATUSES`）。
    """
    name = "attack.pick_next_subgoal"
    bad = registry.call(name, subgoals=[{"sid": "s1", "status": "open"}])
    assert bad.ok, ("这一支是「查过了、输入不合格」，不是工具失败：",
                    bad.meta.get("kind"), bad.error)
    assert bad.data["picked"] is False, bad.data["picked"]
    assert bad.data["subgoal"] is None, bad.data["subgoal"]
    assert bad.data.get("kind") == "unknown_subgoal_status", bad.data
    for key in sorted(CONDITIONAL_KEYS[name]):
        assert key in bad.data, (f"声明里承诺的 `{key}` 在错误支上也没出现",
                                 sorted(bad.data))

    # 成功支那次观测必须仍然是"其余声明键一条不缺"。
    blocking = observations[name]
    assert blocking.comparable, (blocking.ok, blocking.kind, blocking.error)
    rest = (shared_declaration.declared_keys(registry.get(name).returns)
            - CONDITIONAL_KEYS[name])
    assert not (rest - (blocking.keys or set())), (
        "其余声明键在成功支上缺席了 —— 条件键的登记不该顺带放过任何一条：",
        sorted(rest - (blocking.keys or set())))


def test_negative_control_a_declared_key_the_handler_never_returns_makes_the_subset_check_red(
    registry: ToolRegistry, observations: dict[str, Observation]
) -> None:
    """负控：声明里塞一个实现不返回的键 ⇒ 子集判据必须红。

    用的是与真实用例逐字同形的 `_declared_minus_actual`，并且把这个坏 spec
    真的注册进一个注册表再调用（不是拿手工字典冒充「实现」）。
    """
    good = observations["graph.neighbors"]
    assert good.comparable, "夹具要一个 ok=True 的观测"
    assert not _declared_minus_actual(registry.get("graph.neighbors").returns, good), "好样本必须先绿"

    bogus = replace(registry.get("graph.neighbors"), returns="{'concept_id','degree','nonexistent_key'}")
    assert isinstance(bogus, ToolSpec)
    # 夹具自检：`declared_keys` 只认小写下划线键名 —— 用一个不合键名规格的字符串
    # （比如中文或大写）会抽出空集，于是这条负控会变成"绿"，而它本该红。
    # 这个真实的边界（不合规格的声明键会被静默漏掉）写在 test_declarations_... 的
    # docstring 里，不在这里假装它不存在。
    assert declared_keys(bogus.returns) == {"concept_id", "degree", "nonexistent_key"}
    control_reg = ToolRegistry(name="control")
    control_reg.register(bogus)
    control_reg.bound_role = "C"  # `P-14`：`graph.*` 的声明角色是 C/D
    res = control_reg.call("graph.neighbors", concept_id="0000")
    assert res.ok, res.error
    obs = Observation("graph.neighbors", res.ok, res.meta.get("kind"), res.error, res.data, dict(res.meta))
    missing = _declared_minus_actual(bogus.returns, obs)
    assert missing == {"nonexistent_key"}, f"子集判据没抓住多出来的键：{sorted(missing)}"
    # 负控的负控：把声明改回真实键集合后必须重新变绿（门不能永远关着）
    assert not _declared_minus_actual(registry.get("graph.neighbors").returns, obs)


def test_negative_control_an_exempted_tool_is_still_probed_for_real(registry: ToolRegistry) -> None:
    """负控：豁免 ≠ 免检。

    `table.get` 在豁免清单里（data 是「行对象或 None」，形状由表 schema 决定）——
    但豁免的是键集合，不是行为：它照样必须真的被调用、真的返回一行。
    这条断言防止豁免清单退化成「这些工具从此不用管了」。
    """
    assert "table.get" in NO_KEY_SET_EXEMPTIONS
    hit = registry.call("table.get", table="statements", id="0000")
    assert hit.ok and isinstance(hit.data, dict) and hit.meta.get("found") is True
    miss = registry.call("table.get", table="statements", id="9999")
    assert miss.ok and miss.data is None and miss.meta.get("found") is False


# ---------------------------------------------------------------- 3) 三态入口自身的性质


@pytest.mark.parametrize(
    ("returns", "expected_status", "expected_keys"),
    [
        ("{'checked','verified'}", "parsed", {"checked", "verified"}),
        ("{'count','documents':[{'doc_id','kind'}]}", "parsed", {"count", "documents", "doc_id", "kind"}),
        ("{'a'}；后面可以继续跟中文说明（人可读的部分不许被删掉）", "parsed", {"a"}),
        ("", "empty_declaration", set()),
        ("   ", "empty_declaration", set()),
        ("data={src, dst}。", "unparseable", set()),
        ("{concept_id, name, degree}", "unparseable", set()),
        ("data=整数行数。", "unparseable", set()),
        ("{'Bad-Key'}", "unparseable", set()),  # 大写与连字符都不算键名（与旧正则一致）
    ],
)
def test_parse_declared_keys_is_honest_about_all_three_states(
    returns: str, expected_status: str, expected_keys: set[str]
) -> None:
    """三态入口自身：`parsed` / `empty_declaration` / `unparseable` 必须分得开。

    重点是后几行：「没抽到键」与「没有键」是两件事。旧 `declared_keys` 把它们
    折叠成同一个空集，而空集在下游是真空通过。
    """
    keys, status = parse_declared_keys(returns)
    assert (keys, status) == (expected_keys, expected_status)
    # 薄封装必须与三态入口给出同一个键集合（同一判据不许有两份实现，linter R003）
    assert declared_keys(returns) == keys


def test_key_source_provenance_is_complete_and_accurate(registry: ToolRegistry) -> None:
    """来源可审：每个工具的键名是「真跑出来的」还是「读代码读出来的」，必须都登记在册。

    这条断言的价值不在于"证明键名对"（那是前两条的事），而在于：
    「我的键名是从实现读出来的」本身是一句声明，而声明必须可核。
    它同时挡住两种偷懒：

    * 新加的工具没登记来源 ⇒ 红（不许"顺手抄一个"）；
    * 把读代码得来的键名冒名登记成"真跑过" ⇒ 由 `EXECUTED` 与 `CODE_ONLY` 的
      并集与差集断言挡住（两边必须不重叠、且合起来正好是全部 55 个）。
    """
    all_tools = set(registry.names())
    executed = set(EXECUTED_KEY_SOURCE)
    code_only = set(CODE_ONLY_KEY_SOURCE)
    assert not (executed & code_only), f"同一个工具被登记成两种来源：{sorted(executed & code_only)}"
    assert executed | code_only == all_tools, (
        "来源登记与工具名册不一致："
        f"漏登记 {sorted(all_tools - (executed | code_only))}；"
        f"多出 {sorted((executed | code_only) - all_tools)}"
    )
    assert set(EXECUTED_WITH_CAVEAT) <= executed, (
        f"带保留的来源必须先在 EXECUTED 里：{sorted(set(EXECUTED_WITH_CAVEAT) - executed)}"
    )
    assert CODE_ONLY_KEY_SOURCE, (
        "『读代码得来』的清单空了 —— 若确实都已真跑过，请把这条断言连同常量一起改掉，"
        "而不是让它静默地恒真"
    )


def test_declared_keys_still_behaves_exactly_like_before(registry: ToolRegistry) -> None:
    """`declared_keys` 的兼容性：签名、返回值、语义逐字不变（调用方还在用）。

    `returns=` 改写成合规写法之后，它对合规声明的输出必须与「旧实现逐字复刻」
    完全一致 —— 否则这次重构就顺手改了判据的严格程度，而那是另一件事。
    """
    for name in registry.names():
        returns = registry.get(name).returns or ""
        old_impl = set(re.findall(r"'([a-z_][a-z0-9_]*)'", returns))
        assert declared_keys(returns) == old_impl, name
    # 空声明：旧实现返回空集，新实现必须照样返回空集（签名/返回值不变）
    assert declared_keys("") == set()


# ---------------------------------------------------------------- G-23：两条分支同一套键


def test_search_register_declares_keys_that_the_duplicate_branch_also_returns(
    registry: ToolRegistry,
) -> None:
    """负控（`G-23`）：`search.register` 的判重命中支也必须给全声明里的键。

    为什么这条必须单独走一次"重复登记"：上面那条子集判据对每个工具只跑一次
    真实调用，走的是"新建成功"那一支 —— 于是另一支成了声明看不见的缺口，
    `returns=` 只描述主路径也没人发现。修前实测：判重命中支只有 8 个键，
    缺 `path` / `dedup_key` / `type_code` / `processed` / `download`
    ⇒ 调用方得先判 `created` 才能安全读 `lit_id`（而那正是让 `returns=` 说谎的根源）。

    修法与口径（我选定的）：两条分支返回同一套键，分支无关处给诚实的
    `None`/`False`（不许用 `""`/`0` 冒充"没有"）。
    """
    args = {"title": "G-23 判重命中支的键集合", "type_code": sorted(S.LIT_TYPES)[0],
            "summary": "s", "path": "books_probe/register.txt"}
    first = registry.call("search.register", **args)
    assert first.ok, first.error
    assert first.data["created"] is True, first.data

    second = registry.call("search.register", **args)
    assert second.ok, second.error
    assert second.data["created"] is False, second.data

    declared = declared_keys(registry.get("search.register").returns)
    missing = declared - set(second.data)
    assert not missing, (
        f"判重命中支缺少声明里的键：{sorted(missing)} —— "
        "两条分支的键集合必须相同，否则声明只能描述一支，另一支永远是缺口（G-23）"
    )
    # 如实给空值：这两个是"新建成功"那一支才有的东西，本支没发生过
    assert second.data["path"] is None and second.data["download"] is None, second.data
    assert first.data["reason"] is None and first.data["existing"] is None, first.data


# ------------------------------------------------ 诊断（临时）：数组里逐元素的一致性
#
# 这一格是 `SUBSET_CHECK_SCOPE` 自己点名的第二个盲区：
# "它也不检查数组里逐元素的一致性：同一个数组的多个元素被并成一份键集合，
#  所以『元素 A 有、元素 B 没有』这种漂移抓不到。"
#
# 先只打印、不断言 —— 看清规模再决定改法（改声明的措辞、还是改实现的元素构造）。


def _array_element_missing(value: object, path: str = "", out: list[str] | None = None) -> list[str]:
    """递归找"同一个数组里，某些元素缺了别的元素顶层有的键"。

     这里比的是元素的顶层键，不是递归取并集之后的键集合。
    我第一版用了 `_collect_keys`（递归），结果是假阳性：
    某个元素的 `default` 里嵌套着 `{"start","end","label"}`，而另一个元素的 `default`
    是 `0` ——递归取键会把前者那三个键算进那个元素，于是"两个元素的 `default`
    形状不同"被报成了"键不一致"。而调用方读的是 `field["enum"]` 这种顶层键，
    嵌套值的形状本来就允许不同（默认值本来就各不相同）。
    """
    out = [] if out is None else out
    if isinstance(value, dict):
        for k, v in value.items():
            _array_element_missing(v, f"{path}.{k}", out)
    elif isinstance(value, list):
        dicts = [x for x in value if isinstance(x, dict)]
        if len(dicts) > 1:
            per: list[tuple[int, set[str]]] = [(i, set(x.keys())) for i, x in enumerate(dicts)]
            union: set[str] = set()
            for _, ks in per:
                union |= ks
            for i, ks in per:
                miss = union - ks
                if miss:
                    out.append(f"{path}[{i}] 缺 {sorted(miss)}（同数组其它元素顶层有）")
        for i, x in enumerate(value):
            _array_element_missing(x, f"{path}[{i}]", out)
    return out


#: 本判据今天在多少"可比数组"上被评过（数组含 ≥2 个 dict 元素才算可比）。
#: 写死是刻意的（与 `TOOL_COUNT` 同一种做法）：它掉下去就说明判据能评的东西变少了
#: ——"少测了几个"与"都测过了"必须能分开。
#:
#: 2026-10-16：38 → 37，原因是口径 S1（M 只派活）：`conductor.role_spec` 不再返回
#: `actions`（那是一个"数组里全是同形对象"的可比数组）。这是正当的减少——
#: 少的不是判据的覆盖面，而是那一格数据本身被撤掉了；其余 37 个一个没丢。
#: （判据自己的话：「先解释清楚再改这个数」——这段就是那句解释。）
COMPARABLE_ARRAYS_MIN = 37


def _count_comparable_arrays(value: object) -> int:
    """数"这一份 data 里有多少个数组含 ≥2 个 dict 元素"（反真空用：判据要有东西可判）。"""
    n = 0
    if isinstance(value, dict):
        for v in value.values():
            n += _count_comparable_arrays(v)
    elif isinstance(value, list):
        if len([x for x in value if isinstance(x, dict)]) > 1:
            n += 1
        for x in value:
            n += _count_comparable_arrays(x)
    return n


def test_every_element_of_an_array_carries_the_same_top_level_keys(
    registry: ToolRegistry, observations: dict[str, Observation]
) -> None:
    """补上 `SUBSET_CHECK_SCOPE` 自己点名的第二个盲区：数组里逐元素的一致性。
    ## 为什么这一条有独立的价值（不是"更强一点的同一件事"）
    上一条（`declared - actual`）把同一个数组的多个元素并成一份键集合，所以"元素 A 有、元素 B 没有"在它眼里是合规的。而对调用方不是：它按自己在别的元素上看到的形状去读 `field["enum"]`，
    在不带那一格的那些元素上会拿到 KeyError —— 那不是"这个字段没有词表"，是读数与事实不符。
    ## 实测（2026-10-15）
    全部工具里只有 `table.schema` 有这个形态，而它有 132 处（`fields[]` 里只有带词表的那些元素才有 `literal_values` / `vocabulary` / `enum`）。
    那件工具的用途恰恰是"让智能体读受控词表"，所以这一格坏得最不是地方。修法是每个元素都给这三格、不适用时给如实空值（`[]` / `None`）。
    ## 一条不许混进来的东西（我第一版判据就栽在这）
    比的是元素的顶层键，不是递归取并集之后的键集合。递归取键会把元素`default` 里嵌套的 `{"start","end","label"}` 算进那个元素，于是"两个元素的 `default` 形状不同"（合法：默认值本来就各不相同）
    被报成"键不一致" —— 实测那会造出 37 处假阳性。负控`test_negative_control_nested_value_shape_differences_are_not_reported` 钉住这一条。
    """
    bad: list[str] = []
    comparable = 0
    for name in registry.names():
        obs = observations[name]
        if not obs.ok or not isinstance(obs.data, dict):
            # 三态：没跑成的工具这一格"没评过"，不是"评过没问题"。
            # 但它跑不跑得成由上一条（`MAX_SKIPPED = 0`）盯着，这里不重复判。
            continue
        comparable += _count_comparable_arrays(obs.data)
        found = _array_element_missing(obs.data, name)
        if found:
            bad.append(f"  {name}（{len(found)} 处）\n      " + "\n      ".join(found[:4]))
    assert not bad, (
        "同一个数组里的元素**顶层键**不一致 ⇒ 按声明读那些键的调用方会拿到 KeyError；"
        "要么让每个元素都带上那些键（不适用时给如实空值），要么别在声明里承诺它：\n"
        + "\n".join(bad)
    )
    assert comparable >= COMPARABLE_ARRAYS_MIN, (
        f"可比的数组只剩 {comparable} 个（下限 {COMPARABLE_ARRAYS_MIN}）⇒ "
        "这一条正在越来越少的东西上被评，先解释清楚再改这个数"
    )


def test_negative_control_the_element_check_turns_red_on_a_non_uniform_array() -> None:
    """负控：喂一个"元素 A 有、元素 B 没有"的结构，判据必须报出来。"""
    dirty = {"candidates": [{"title": "a", "enum": [1]}, {"title": "b"}]}
    found = _array_element_missing(dirty, "t")
    assert found, "非一致的数组没被报出来 ⇒ 这条判据是橡皮图章"
    assert any("enum" in line for line in found), found


def test_negative_control_nested_value_shape_differences_are_not_reported() -> None:
    """负控（钉住我第一版的假阳性）：嵌套值的形状不同是合法的，不许报。"""
    clean = {"fields": [{"name": "a", "default": [{"start": 1, "end": 2}]},
                        {"name": "b", "default": 0}]}
    assert _array_element_missing(clean, "t") == [], (
        "把「两个元素的 default 形状不同」报成了「键不一致」—— 那是假阳性"
    )


# ---------------------------------------------------------------- 2b) 反方向（2026-10-15 加）


def _undeclared_top_level(returns: str, obs: Observation) -> list[str]:
    """`actual − declared`，只看顶层键。

    为什么只看顶层：深层键（`graph.build` 里 `'true'`/`'false'` 那种查表的键）
    不是"字段"，全枚举既不必要也没用；而调用方按 `data["x"]` 读的是顶层。
    """
    declared = shared_declaration.declared_keys(returns)
    return sorted(k for k in obs.data if k not in declared)


def test_no_tool_returns_a_top_level_key_it_does_not_declare(
    registry: ToolRegistry, observations: dict[str, Observation]
) -> None:
    """补上 `SUBSET_CHECK_SCOPE` 的第一个盲区：实跑给了、而声明没提的键。
    ## 为什么这一条值得存在（2026-10-15 更正了一条我自己的错判）
    我此前判它"按比例不动"，依据是"声明不全只会让调用方少看到字段"。那句的后果算轻了：`tools/base.py:721` 逐字 `description = summary + "\\n返回：" + returns`⇒
    `returns` 会拼进 function-calling 的 `description`，也就是模型看得到。模型读到的就是这一串键；声明里没有的字段，它不知道存在，于是不会用。
    实测的代价（2026-10-13 那批 16 件里最重的一件）：`doc.scan_claim` 的声明只列`{checked,claim_id,ok,findings,error_count,warning_count}`，
    而它实跑还给`status_axis` / `undecided_reason` —— 那两格正是三态（"这条没查成"与"这条查过没问题"靠它们分开）。模型看不到它们，三态纪律在模型这一侧又折回去了。
    ## 今天的读数
    全 123 个工具、零个顶层键未声明（2026-10-15 一次清完：先补 6 件最重的，再补剩下 10 件）。下面的反真空与负控保证这条判据不是"扫了个寂寞"。
    """
    bad: list[str] = []
    checked = 0
    for name in registry.names():
        obs = observations[name]
        spec = registry.get(name)
        if name in NO_KEY_SET_EXEMPTIONS:
            continue
        if not obs.ok or not isinstance(obs.data, dict):
            # 三态：没跑成的工具这一格"没评过"，不是"评过没问题"。
            # 它跑不跑得成由上面那条子集判据的 `MAX_SKIPPED = 0` 盯着。
            continue
        checked += 1
        extra = _undeclared_top_level(spec.returns, obs)
        if extra:
            bad.append(f"  {name}：声明里没有 {extra}\n      returns={spec.returns!r}")
    assert not bad, (
        "这些工具**实跑返回了、而 `returns=` 里没提**的顶层键 ⇒ "
        "模型（它读的就是 `returns`，见 `tools/base.py:721`）不知道这些字段存在：\n"
        + "\n".join(bad)
    )
    assert checked >= DECLARED_COVERAGE_MIN, (
        f"这一条只在 {checked} 个工具上评过（下限 {DECLARED_COVERAGE_MIN}）⇒ "
        "它正在越来越少的东西上被评，先解释清楚再改这个数"
    )


#: 本判据今天在多少个工具上被评过。写死是刻意的（与 `TOOL_COUNT` 同一种做法）。
DECLARED_COVERAGE_MIN = 70


def test_negative_control_the_undeclared_check_turns_red_on_a_missing_key() -> None:
    """负控：声明少了一个键时必须报出来（否则这条判据是橡皮图章）。"""
    obs = Observation("probe", True, None, None, {"a": 1, "b": 2}, {})
    assert _undeclared_top_level("{'a'}", obs) == ["b"]

