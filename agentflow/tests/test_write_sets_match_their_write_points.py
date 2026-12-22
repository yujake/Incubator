# -*- coding: utf-8 -*-
"""写集 == 实际写点集合（WRITESETFIX 路，2026-11-22）。

## 为什么要有这一条

`capabilities.WRITE_SETS[role]` 不是"权限闸"，它是并发轴的读数：
`policy.estimate_write_conflict` / `policy.waves_of` 只拿它算"哪两个调用不该同波"
（表级交集 → `rowscope` 的行面下沉）。所以漏一张表 = 漏算一对冲突，
而漏算不会报错：两个写者照常并发跑，撞行的后果落在数据上、不落在读数上。

真机 `projects/lp-ball-15` 的两条读数（`data/events.jsonl`，`op in {upsert,delete}`）：

| 实际写者 | 表 | 事件数 | 改前写集里有吗 |
|---|---|---|---|
| `agent-A` / `agent-A-A1..A5` | `lit_candidates` | 219 | 没有（A 只声明了 literature / search_requests） |
| `secretary-B` | `dependencies` | 6 | 没有（而 G 的写集里有它 ⇒ `B×G` 这一对从没被算成冲突） |

根因不是"谁忘了填一格"，是没有一条机器判据把写集与写点钉在一起：
`tests/test_d_write_set_matches_the_tables_it_writes.py` 只给 D 一个人做了
"跑一趟、拿事件流现算、与写集比"；别的角色没有任何同等强度的判据，
于是"写点在代码里长出来、写集没跟着长"这件事在盘上完全静默。

## 判据（本文件）

| # | 判据 | 红了说明什么 |
|---|---|---|
| a | 逐角色：源码里算出的写点集合 == `WRITE_SETS[role]` ∪ `OFF_SET_WRITES[role]` − `RESERVED_IN_SET[role]` | 有人加了写点没改写集（漏算冲突），或写集里留着一张没人写的表 |
| b1 / b2 | 双反真空：给某角色多一处写 ⇒ 必红；从写集里删一张实际在写的表 ⇒ 必红 | 上面那条判据真的在比"写点"，不是照抄声明 |
| c | 每一个有写点的源文件都登记过归属（角色通道或"不属于任何角色"） | 新开一个写模块时不许静默落在判据之外 |
| d | 通道扫描不空：每个角色至少一条通道、A 的 `lit_candidates` 与 B 的 `dependencies` 真的被扫到 | 扫描器坏了（例如全部返回空集）与"写集是对的"必须分得开 |
| e / e2 | `RESERVED_IN_SET` 自我清理（预留的表一旦真被写了必红）＋ `OFF_SET_WRITES` 不许是假登记 | 预留项不会变成永久借口；"不进写集"的登记必须真有对应写点 |
| f | 函数级通道（`FUNCTION_WRITE_CHANNELS`）不许是假登记：键里的文件与函数真的在盘上、函数里真的有写点、那些写点真的落进了登记角色的扫描结果 | 共享文件里的写点被登记成"某个角色的"、实际却已改名/搬走 —— 那会让 D 的 `documents` 又一次从写集里静默消失 |

## 为什么"实际写点"从源码算，而不是从事件流算

事件流要真机跑过才有（`projects/**` 只读、且一次真机覆盖不到全部动作）；
本判据要在 CI 里对每一次改动都跑。所以它用 AST 从源码现算：
`tx.upsert(T, …)` / `tx.append` / `tx.insert_unique` / `tx.mark_dirty` 且 T 是字面量，
与 `capabilities._write_calls_in` 同一族口径（读不算写、`store.tx(T)` 本身不算写 ——
`store.tx` 声明的是锁面，不是写面；D 的 `relations` 就是"锁面非写面"的实例）。

秘书代写也算：`secretary_deps.py` 的写者写作 `actor=f"secretary-{self.role}"`，
而行本身是 B 的产出（`STATEMENT_WRITER_ROLES = ("B",)` 是那条路的角色闸）⇒
`secretary_*.py` 按 B 的通道登记，`dependencies` 因此落在 B 的写点里。

## 三态

算不出（动态表名 / 找不到函数 / 文件读不了）不是空集：动态表名逐个登记在
`_DYNAMIC_WRITE_POINTS` 里（今天四份文件：`tools/table_tools.py` 的通用写口、
`conceptrows.py` 与两份秘书模块里的过渡表名 `CR.LEGACY_TABLE`），登记之外的动态写点直接判红。
"""
from __future__ import annotations

import ast
import functools
import pathlib
import re
import sys

import pytest

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"
_AGENTFLOW = SRC / "agentflow"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from agentflow import capabilities as CAP  # noqa: E402
from agentflow import schema as S  # noqa: E402

#: 写入某张表的事务方法（与 `capabilities._write_calls_in` 同一族：
#: `upsert` / `append` / `insert_unique` / `mark_dirty`）。读方法一个都不算。
_WRITE_METHODS = frozenset({"upsert", "append", "insert_unique", "mark_dirty"})

#: 夹具函数名：自检 / 种数据用的写点，不是角色的产品写点
#: （实测形态：`agent_g/core.py::_selftest` 写 statements、`agent_d/core.py::_selftest`
#: 写 relations / literature / analysis_reports —— 照单全收会把它们算成 G/D 的实际写点，
#: 而那些行永远不会在生产路径上出现）。
_FIXTURE_FN = re.compile(
    r"(^_?selftest$|^selftest|^_selftest|^_seed|_seed_|fixture|^build_dataset$)")

#: 夹具文件：`selftest.py` 是整个模块的自检，`__main__.py` 是脚本入口（演示 / 夹具）。
#: 两者都不是角色被召唤时走的产品路径。
_FIXTURE_FILES = frozenset({"selftest.py", "__main__.py"})

# ---------------------------------------------------------------- 通道表
#
# 键是相对 `src/agentflow` 的 glob（`fnmatch` 语义），值是 `(角色们, 为什么这份文件的写点
# 算这些角色的)`。表名不在这里登记 —— 表名由 AST 从文件里现算，这里只回答
# "这份文件是谁的写通道"。于是"往通道文件里加一处写" 必然让 a 判据红
# （新人想改写集，只能改 `specs/<角色>.py` 的声明，而那一步在禁改区、要人审）。
#
# 一个文件可以属于多个角色（`conjectureledger.py` 是 E/F/B 三个产出侧共用的唯一写点）。
WRITE_CHANNELS: dict[str, tuple[tuple[str, ...], str]] = {
    # ---- 角色自己的实现包（一个 agent_<角色> 包就是一个角色的实现）
    "agent_a/*.py": (("A",),
                     "A 的实现包：`run_once` / `clear_stage` / `core` / `search_literature`"),
    "agent_b/*.py": (("B",),
                     "B 的实现包：`run_once` / `register_statement` / `core` / `open_polish_copy`"),
    "agent_c/*.py": (("C",),
                     "C 的实现包：`_support.AnalysisReport.persist`（analysis_reports 的"
                     "唯一落盘实现）/ `core._submit_gap_requests`（search_requests）"),
    "agent_d/*.py": (("D",),
                     "D 的实现包：`propose_question` / `ingest` / `poll` / `research` / "
                     "`adjudicate`"),
    "agent_e/*.py": (("E",), "E 的实现包：`run_experiment`"),
    "agent_f/*.py": (("F",),
                     "F 的实现包：`create_plan` / `core._write_plan` / `autosubmit`"),
    "agent_g/*.py": (("G",), "G 的实现包：`revise`（documents / review_findings）"),
    "agent_h/*.py": (("H",), "H 的实现包：`_support` / `core`"),
    "agent_l/*.py": (("L",), "L 的实现包：`record`（experiments 那一行）"),
    "agent_v/*.py": (("V",),
                     "V 的实现包：今天一处字面量写点都没有 —— V 的写入面是工作区文件"
                     "（`verifications/<号>.jsonl` / `out/vsigns/<sha>.json`），"
                     "以及它秘书翻命题行第 3 位那一格（见 `OFF_SET_WRITES`）"),
    # ---- 共享写通道（表名由 AST 算，归属按"只有它会经这份文件写"的证据登记）
    "litstage.py": (("A",),
                    "`lit_candidates` 的唯一写口（七处 `tx.upsert`）：A 的 `lit.stage_*` 族"
                    "与 `run_once` 都经它。别的引用都不写：`closing.py` 只调它的读数"
                    "（`pending_all_delegations` / `pending_scope_note` / `intake_provenance`），"
                    "`tools/table_tools.py` 只 import 它的异常类型 `LitStageError`"),
    "locallib.py": (("A",),
                    "`A.ingest_local` / `search.ingest_local` 的落库口"
                    "（literature + search_requests 的登记行）"),
    "tools/search_tools.py": (("A",),
                              "A 的工具面 `search.*` / `lit.*`：`search.register` / "
                              "`lit.admit` / `lit.admit_all` 的写口"),
    "tools/text_tools.py": (("A",),
                            "`text.extract` 落 literature 的抽取路径与读数"),
    "tools/research_tools.py": (("D",),
                                "D 的工具面 `research.*`：`submit_gap` / `write_note` / "
                                "`set_status`"),
    "tools/doc_tools.py": (("G",),
                           "G 的工具面 `doc.build_document` / `doc.register_dependency`"
                           "（写 documents 与 dependencies）。同文件的"
                           "`record_research_report` 是 D 的写口 —— 见 `FUNCTION_WRITE_CHANNELS`"),
    "paperledger.py": (("G",),
                       "论文映射行的库函数（`map_theorem` 写一条 dependencies）：今天生产路径"
                       "走 `doc.register_dependency`，这一份是同一张表的第二个写口 ⇒ 归 G"),
    "tools/review_tools.py": (("H",),
                              "H 的工具面 `review.*`：`review_document` / `verify_fixes` / "
                              "`record_finding` / `report`"),
    # 2026-11-27（CEDT-OWN）：`analysis_tools.py` 此前只有登记口（写发生在
    # `agent_c._support.persist`，跨模块）⇒ 文件里没有字面量写点，不在本表；本笔新增的
    # `edit_report` 在同一个文件里 `tx.upsert("analysis_reports", …)`（改自己交过的那一行 +
    # 追加留痕那一格（键名见 `analysis_tools.AMENDMENTS_KEY`）），于是它成了有写点的文件，必须登记归属。
    "tools/analysis_tools.py": (("C",),
                                "C 的产出面 `analysis.*`：`edit_report` 改自己交过的那一份报告"
                                "（同一张 `analysis_reports`；登记口 `register_report` 的写仍在 "
                                "`agent_c._support.persist`）"),
    "agent_loop.py": (("H",),
                      "`review.report` 的回写：`_write_report_axis` / "
                      "`_stamp_open_finding_axis` 把判词落 documents（只此两处写点）"),
    "conjectureledger.py": (("B", "E", "F"),
                            "猜想台账的唯一写点（`conjectureledger.register`）："
                            "E 的实验 / F 的稿命题 / B 的收录三族各调一次"),
    # B 的秘书（`secretary-<role>` 这一族 actor）：`STATEMENT_WRITER_ROLES = (\"B\",)`
    # 是那条路的角色闸，所以这些文件里的 statements / dependencies 写点算 B 的。
    "secretary_concept.py": (("B",), "B 的秘书：概念行落 `statements`"),
    "secretary_merge.py": (("B",), "B 的秘书：同义概念合并落 `statements`"),
    "secretary_proofkind.py": (("B",), "B 的秘书：同一种类不同版本合并落 `statements`"),
    "secretary_statement_meta.py": (("B",), "B 的秘书：命题元信息 / 落行落 `statements`"),
    "secretary_statement_tx.py": (("B",), "B 的秘书：登记命题的主事务落 `statements`"),
    "secretary_vacant.py": (("B",), "B 的秘书：填空缺路径落 `statements`"),
    "secretary_deps.py": (("B",),
                          "B 的秘书：`_write_dep_steps` 落 `dependencies`（`record_statement` "
                          "与 `record_proof_deps` 两条入口）"),
    "statementabandon.py": (("B",), "B 的秘书路：命题放弃落 `statements`"),
    "statementrefute.py": (("B",),
                           "B 的秘书路（`secretary_statement_meta` 调 `refute_statement`）："
                           "证伪落 `statements`"),
    "refusalfault.py": (("F",),
                        "F 的攻坚稿拒因留痕：`record_step_refusal` 把拒因写回既有的 "
                        "attack_plans 行（`framework_error` 那一档）—— 只有 F 有 attack plan"),
    # V 的写入面（工作区文件之外的命题行那一格）：见 `OFF_SET_WRITES[(\"V\", \"statements\")]`
    "v_sign.py": (("V",), "V 的落签：命题行五元位第 3 位那一格"),
    "vsigns.py": (("V",), "V 的签台账与命题行的联动"),
    "v_grades.py": (("V",), "V 的等级修复（`apply=True` 时逐条落 statements）"),
    # 主控
    "conductor.py": (("M",), "主控的表（`tasks`）：见 `OFF_SET_WRITES[(\"M\", \"tasks\")]`"),
}

#: 文件级通道不够细的那一格：共享写文件里"只有这一个函数"的写点算某个角色的。
#: 键是 `相对 src/agentflow 的路径::顶层函数名`，值是 `(角色们, 为什么)`。
#:
#: 为什么需要它（`G-REVISE-CLOSE` 实测的缺口）：`capabilities.WRITE_SETS["D"]` 没有
#: `documents`，而 `AgentD.write_report` 会经 `doc_tools.record_research_report` 落一行
#: `documents(kind=research)`。文件级通道把整份 `tools/doc_tools.py` 算给 G ⇒ D 的真实
#: 写点在声明层不可见（并发轴漏算 D×G）。把 `record_research_report` 这一格单独算给 D，
#: 同时也不把同文件的 `dependencies`（`register_dependency`）算进来。
#: 函数级通道是独占的：命中的证据行不再算给文件级通道的角色（同一张表若同文件
#: 别处也写，那些证据行保留 —— 例如 `doc.build_document` 仍归 G 的 `documents`）。
FUNCTION_WRITE_CHANNELS: dict[str, tuple[tuple[str, ...], str]] = {
    "tools/doc_tools.py::record_research_report": (
        ("D",),
        "D 的研究报告落点（`agent_d.write_report` → 它）：只 upsert `documents` 的"
        " `kind=research` 一行。同文件的 `build_document` / `register_dependency` 仍归 G"),
}

#: 有写点、但不属于任何角色的文件（每条写清"这些写点算谁的 / 为什么不算角色的"）。
#: 判据 c 要求：`src/agentflow/**` 里每一个有写点的文件都在 `WRITE_CHANNELS` 或这里。
NOT_ROLE_CHANNELS: dict[str, str] = {
    "open_polish_read.py": "自愈 S6 续跑把优化义务送回在册 B / 继承复位 polish token 的 state（优化中→未优化）：不是任何角色的动作，不进角色写集；写点只改 tasks.artifacts 的 state 字段",
    "cli.py": "CLI 入口（`agentflow submit` 直接入队一条 search_requests），不是角色动作",
    "pipeline.py": "`agentflow run` 的开发/演示管线（`cli.cmd_run` 调 `run_pipeline`），"
                   "不是任何角色的实现路径",
    "conceptrows.py": "过渡层：`upsert_legacy_shaped` 写的是过渡期表名（`LEGACY_TABLE`），"
                      "表名不是字面量 ⇒ 见 `_DYNAMIC_WRITE_POINTS`",
    "statementrowcells.py": "`agentflow repair --fix-proof-text / --fix-manuscript-id` 的两格"
                            "回写（`repair_cells._write_rows`，`actor=\"repair\"`）：修复命令"
                            "不是任何角色的动作，不进角色写集。它写的 `statements` 两格"
                            "（`proof_text` / `manuscript_id`）不在 `STATEMENT_LAND_OPS` 的"
                            "收录面上，但走的是同一条 `store.tx` 写口；写权限面仍由"
                            "`store.direct_write_refusal` 与秘书的角色判据守",
    "proofhistoryrepair.py": "`agentflow repair --fix-proof-history` 的整笔回写"
                              "（`store.tx(\"statements\", actor=\"repair\")` 里逐条 "
                              "`tx.upsert(\"statements\", row, …)`，按条目自己记的 sha 修"
                              "`proof_history`）：修复命令不是任何角色的动作，不进角色写集。"
                              "它只改 statements 的 `proof_history` 一格，走的是同一条 "
                              "`store.tx` 写口；写权限面仍由 `store.direct_write_refusal` "
                              "与秘书的角色判据守",
    "tokenmeter.py": "用量记账（tasks / usage_ledger），框架级，不是角色写点",
    "runflow.py": "运行流水账（tasks），框架级",
    "pendingheal.py": "假 pending 自愈（item_state=done ⇒ status=done 的 tasks 回写）：每次起跑/停机自愈，框架级，不是角色写点",
    "stopctl.py": "停机时改 tasks 的剩余项，框架级",
    "projects.py": "项目抽取任务（tasks），框架级",
    "manuscriptclosing.py": "收工自动交差（tasks），框架级",
    "manuscriptsubmission.py": "送签 / 收稿状态（tasks），框架级",
    "secretary_retire.py": "秘书的退休结算（tasks），框架级",
    "tools/clock_tools.py": "时钟的邮箱行（tasks），框架级",
    "tools/table_tools.py": "通用表格写口（`table.create/update/delete` 与停用面），"
                            "表名是参数 ⇒ 见 `_DYNAMIC_WRITE_POINTS`",
    "webui/writes.py": "Web 提交入口（`web-submit`），不是角色动作",
    "faculty_checks.py": "只有 `selftest` 一处写点（夹具）",
    # 2026-12-12（并行三路）：这三族有字面量写点（`experiments` / `usage_ledger`），但
    # 它们的写都发生在「框架级记账 / 停机结算 / 存量修复命令」里，不是任何角色的一次
    # 动作 —— 登记在这里而不是塞进某个角色的写集：写集是并发轴的读数，把它算给某个
    # 角色会让那一格凭空多一张「这一趟可能与谁冲突」的表。
    "chargefallback.py": "记账失败的兜底（`usage_ledger` 的待补行）：框架级记账，不是角色写点"
                          "（与 `chargebatch` / `tokenmeter` 同一族）",
    "stopsurvey.py": "停一支之前的受控结算（`experiments` 按 `run_failed` 撤销 + 产物台账"
                     "补登）：`conductor.stop` 在 dispose 之前走完的一步，不是任何角色的动作",
    "voidedtaskbackfill.py": "`repair --backfill-voided-by-task` 的整笔回写（只改 `voided_by_task`"
                             " 一格）：修复命令不是任何角色的动作，不进角色写集；写权限面仍由 "
                             "`store.direct_write_refusal` 守",
    "voidexperimentsrepair.py": "`repair --void-experiments` 的整笔回写（按会话原话补落 `voided`）："
                                "修复命令不是任何角色的动作，不进角色写集；调用者身份取行上的 "
                                "`owner_instance_code`，权限面仍由那一格判",
    "defectiveexhaustionrepair.py": "`repair --downgrade-defective-exhaustion` 的整笔回写"
                                     "（只改 V 判「有毛病」的穷举证明行的 `evidence_kind` 与行上"
                                     "留痕）：修复命令不是任何角色的动作，不进角色写集；判据是 "
                                     "V 的台账判词（`numericproof.exhaustion_backing`），"
                                     "不是角色写权限",
    # 2026-12-15：上面那条修复命令拆出的两份（只为压回体量软基线，口径未改）。
    # 写点仍在 `store.tx('experiments', actor='repair')` 里逐行 upsert，
    # 表名是字面量，所以它们会进 `files_with_write_points`，必须登记归属。
    "exhaustionrestorerepair.py": "`repair --restore-defective-exhaustion` 的整笔回写"
                                   "（按修复后的会审把被误降的穷举证明行恢复成 proof，只改 "
                                   "`evidence_kind` 与行上留痕）：修复命令不是任何角色的动作，"
                                   "不进角色写集；它是 `defectiveexhaustionrepair.py` 拆出的"
                                   "同一条维护路，调用者身份取 `actor='repair'`，"
                                   "写权限面仍由 `store.direct_write_refusal` 守",
    "exhaustionrelinkrepair.py": "`repair --relink-exhaustion-report` 的整笔回写"
                                  "（E 改报告后把行上的报告绑定重落成盘上当前那一份，只改 "
                                  "`observations.exhaustion_report` 与留痕）：修复命令不是任何"
                                  "角色的动作，不进角色写集；同族维护路，`actor='repair'`，"
                                  "不补签、不降档，写权限面仍由 `store.direct_write_refusal` 守",
}

#: 实际写、但登记为不进写集的 (角色, 表) -> 理由。
#: 两种来源，都要写清"为什么它不是并发轴上的那张表"：
#:   ① 框架记账表（`tasks`）：主控的表（`CONDUCTOR_WRITE_SET`），角色侧只在自动交差那一格
#:      写自己那一行；把它算进每个角色的写集 = 每个角色与主控冲突 ⇒ 写集失去区分度。
#:   ② 秘书代写（V 的 statements）：既有登记在 `capabilities.READ_ONLY_WRITE_EXCEPTIONS["V"]`
#:      的长注释里 —— "把 statements 填进 V 的写集等于对外宣称 V 能改命题行"（放宽权限面）。
OFF_SET_WRITES: dict[tuple[str, str], str] = {
    ("B", "tasks"): "`open_polish_copy` 的自动交差只写自己那一行 tasks；tasks 是主控的表"
                    "（`capabilities.CONDUCTOR_WRITE_SET`）",
    ("F", "tasks"): "`autosubmit` 的自动交差只写自己那一行 tasks；同上",
    ("M", "tasks"): "主控自己的表（`capabilities.CONDUCTOR_WRITE_SET`）；"
                    "`WRITE_SETS[\"M\"]` 是空集，并发含义登记在 `EMPTY_WRITE_SETS[\"M\"]`",
    ("V", "statements"): "V 的秘书翻命题行五元位第 3 位那一格（`v_sign` / `vsigns`）；"
                         "既有登记见 `READ_ONLY_WRITE_EXCEPTIONS[\"V\"]` 的长注释："
                         "把 statements 填进 V 的写集等于对外宣称 V 能改命题行",
}

#: 写集里有、实际没写 -> 理由（"预留项"）。今天为空：修完 A/B 两格之后，
#: 11 个角色 × 每一张声明的表都能在源码里点到写点。非空必须逐条写理由，
#: 且这一条会被判据 e 自查（真的被写了就必须删掉这条登记）。
RESERVED_IN_SET: dict[tuple[str, str], str] = {}

#: 算不出表名的写点（动态）：文件 -> 理由。登记之外的动态写点直接判红。
_DYNAMIC_WRITE_POINTS: dict[str, str] = {
    "tools/table_tools.py": "`table.create/update/delete(..., table=<参数>)`：表名由调用方给，"
                            "静态算不出；它是通用写口，由 `store.direct_write_refusal` 守"
                            "命题台账（statements / dependencies），不进角色写集",
    "conceptrows.py": "`upsert_legacy_shaped` 写 `CR.LEGACY_TABLE`（过渡期表名，不是字面量）",
    "secretary_concept.py": "`write_concept_row` 顺带镜像 `CR.LEGACY_TABLE`（同上）",
    "secretary_statement_tx.py": "`_record_statement_tx` 顺带镜像 `CR.LEGACY_TABLE`（同上）",
    "inherit.py": "继承入口的整表写入（`tx.upsert(table, row)`，`table` 取自 "
                  "`INHERIT_TABLES` 那七张表的常量元组）：表名不是字面量、也不是任何"
                  "角色的动作 —— 它是 `agentflow init --inherit-from` 的框架级落盘"
                  "（`actor=\"inherit\"`），不进角色写集；真正的写权限面仍由 "
                  "`store.direct_write_refusal` 与秘书的角色判据守",
    "inherit_land.py": "继承落盘半的整表写入（`tx.upsert(table, ...)`，`table` 取自 "
                       "`INHERIT_TABLES`）：与 `inherit.py` 同一条框架级落盘通道"
                       "（`actor=\"inherit\"`），表名不是字面量，不进角色写集",
    "programmigrate.py": "程序命名迁移的整表改写（`tx.upsert(table, row)`，`table` 取自 "
                         "`INHERIT_TABLES`）：`agentflow repair --fix-program-names` 的"
                         "框架级落盘（`actor=\"repair\"`），不是任何角色的动作",
    # 2026-12-12：同一族的第五条修复命令。表名取自模块自己的 `SCOPE` 那两张
    # （experiments / attack_plans），静态算不出字面量 ⇒ 逐条登记，不静默跳过。
    "danglingquestionrepair.py": "`repair --fix-dangling-question-ref` 的整笔回写"
                                 "（`tx.upsert(table, row)`，`table` 取自 `SCOPE` 那两张："
                                 "experiments / attack_plans）：修复命令不是任何角色的动作"
                                 "（`actor=\"repair\"`），表名不是字面量，不进角色写集",
}


# ---------------------------------------------------------------- 扫描器


def _fixture_owner(tree: ast.AST) -> set[int]:
    """这一份 AST 里"属于夹具"的节点 id（夹具函数体 / `if __name__` 块）。"""
    out: set[int] = set()

    def walk(node: ast.AST) -> None:
        for child in ast.iter_child_nodes(node):
            fixture = False
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                fixture = bool(_FIXTURE_FN.search(child.name))
            elif isinstance(child, ast.If):
                try:
                    fixture = "__name__" in ast.unparse(child.test)
                except Exception:  # noqa: BLE001 —— 解不出源码就按"不是夹具"处理
                    fixture = False
            if fixture:
                for sub in ast.walk(child):
                    out.add(id(sub))
            walk(child)

    walk(tree)
    return out


def _read_write_points(path: pathlib.Path) -> tuple[dict[str, list[str]], list[str]]:
    """一份源文件的字面量写点：`{表: [证据行…]}` 与"算不出"的动态写点清单。

    只认 `tx.<写方法>("<字面量表>", …)`：接收者必须叫 `tx`（`store.tx(...)` 返回的事务
    对象），读方法不算写，`store.tx(T)` 本身不算写（那是锁面声明）。夹具函数体跳过。
    """
    import warnings

    try:
        source = path.read_text(encoding="utf-8")
        with warnings.catch_warnings():
            # 别的模块里有非法的转义序列（`"\d"` 之类），`ast.parse` 会发 DeprecationWarning；
            # 那与"写点在哪儿"无关，不该把一整条判据的输出淹掉。
            warnings.simplefilter("ignore", DeprecationWarning)
            warnings.simplefilter("ignore", SyntaxWarning)
            tree = ast.parse(source)
    except (OSError, SyntaxError):  # pragma: no cover - 盘上文件坏了不是本判据的题
        return {}, [f"{path.name}: 读不了 / 解析不了"]
    fixture = _fixture_owner(tree)
    tables: dict[str, list[str]] = {}
    dynamic: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or id(node) in fixture:
            continue
        fn = node.func
        if not (isinstance(fn, ast.Attribute) and fn.attr in _WRITE_METHODS
                and isinstance(fn.value, ast.Name) and fn.value.id == "tx"):
            continue
        if not node.args:
            dynamic.append(f"{path.name}:{node.lineno} <无参>")
            continue
        first = node.args[0]
        if isinstance(first, ast.Constant) and isinstance(first.value, str):
            tables.setdefault(first.value, []).append(f"{path.name}:{node.lineno}")
        else:
            try:
                shown = ast.unparse(first)
            except Exception:  # noqa: BLE001
                shown = "<解不出>"
            dynamic.append(f"{path.name}:{node.lineno} {shown}")
    return tables, dynamic


#: `write_points` 的缓存版（一条判据文件里会重复扫同一批文件：全树约 350 份 `.py`，
#: 不缓存就白烧四遍解析）。返回值只读。
write_points = functools.lru_cache(maxsize=1024)(_read_write_points)


def _read_function_write_points(path: pathlib.Path) -> dict[str, dict[str, list[str]]]:
    """一份源文件里每个顶层函数的字面量写点：`{函数名: {表: [证据行…]}}`。

    与 `_read_write_points` 同一族口径（只认 `tx.<写方法>("<字面量表>", …)`、
    夹具函数跳过），区别只在归属粒度：`FUNCTION_WRITE_CHANNELS` 要能说
    "共享写文件里只有这一个函数的写点算某个角色"。嵌套函数算在它所属的顶层函数里。
    """
    import warnings

    try:
        source = path.read_text(encoding="utf-8")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            warnings.simplefilter("ignore", SyntaxWarning)
            tree = ast.parse(source)
    except (OSError, SyntaxError):  # pragma: no cover - 盘上文件坏了不是本判据的题
        return {}
    fixture = _fixture_owner(tree)
    out: dict[str, dict[str, list[str]]] = {}
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if id(node) in fixture or _FIXTURE_FN.search(node.name):
            continue
        tables: dict[str, list[str]] = {}
        for sub in ast.walk(node):
            if id(sub) in fixture or not isinstance(sub, ast.Call):
                continue
            fn = sub.func
            if not (isinstance(fn, ast.Attribute) and fn.attr in _WRITE_METHODS
                    and isinstance(fn.value, ast.Name) and fn.value.id == "tx"):
                continue
            if not sub.args:
                continue
            first = sub.args[0]
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                tables.setdefault(first.value, []).append(f"{path.name}:{sub.lineno}")
        if tables:
            out[node.name] = tables
    return out


#: 函数级写点的缓存版（`_scan_cached` 对每个文件最多取一次）。
function_write_points = functools.lru_cache(maxsize=1024)(_read_function_write_points)


def _match(p: pathlib.Path, pattern: str,
           src_root: pathlib.Path = _AGENTFLOW) -> bool:
    """相对 `src_root` 的 glob 匹配（用 `PurePosixPath.match` 的 `**` 语义）。"""
    rel = p.relative_to(src_root).as_posix()
    return pathlib.PurePosixPath(rel).match(pattern)


def _scan_cached(src_root: str) -> dict:
    """`scan()` 的本体（按根缓存：一条判据文件里要扫四遍，不缓存就白烧四遍解析）。

    调用方不许改返回值（缓存共享同一个 dict）。
    """
    root = pathlib.Path(src_root)
    actual: dict[str, dict[str, list[str]]] = {r: {} for r in (*S.ROLES, S.CONDUCTOR_ROLE)}
    dynamic: dict[str, list[str]] = {}
    for py in sorted(root.rglob("*.py")):
        if py.name in _FIXTURE_FILES:
            continue
        rel = py.relative_to(root).as_posix()
        tables, dyn = write_points(py)
        if dyn:
            dynamic.setdefault(rel, []).extend(dyn)
        # 函数级通道先登记：它命中的证据行从文件级通道里摘掉（见 FUNCTION_WRITE_CHANNELS
        # 的"独占"说明）。即使这份文件没有文件级写点（`tables` 空），函数级登记也照算。
        claimed: dict[str, set[str]] = {}
        for key, (roles, _why) in FUNCTION_WRITE_CHANNELS.items():
            file_part, _, func = key.partition("::")
            if file_part != rel:
                continue
            func_tables = function_write_points(py).get(func) or {}
            for role in roles:
                for table, where in func_tables.items():
                    actual[role].setdefault(table, []).extend(where)
            for table, where in func_tables.items():
                claimed.setdefault(table, set()).update(where)
        if not tables:
            continue
        owners: set[str] = set()
        for pattern, (roles, _why) in WRITE_CHANNELS.items():
            if _match(py, pattern, root):
                owners.update(roles)
        for role in owners:
            for table, where in tables.items():
                kept = [w for w in where if w not in claimed.get(table, ())]
                if kept:
                    actual[role].setdefault(table, []).extend(kept)
    return {"roles": actual, "dynamic": dynamic}


_scan_lru = functools.lru_cache(maxsize=8)(_scan_cached)


def scan(src_root: pathlib.Path = _AGENTFLOW) -> dict:
    """把整棵源码树算成 `{角色: {表: [证据…]}, "dynamic": {文件: [证据…]}}`。

    `src_root` 是形参（不是模块级的隐式常量）：判据 b 用它拿一棵合成的小树跑反真空。
    """
    return _scan_lru(str(src_root))


def files_with_write_points(src_root: pathlib.Path = _AGENTFLOW) -> set[str]:
    """整棵树里有字面量写点的文件（判据 c 的输入：一个都不许漏登记）。"""
    root = pathlib.Path(src_root)
    return {py.relative_to(root).as_posix()
            for py in sorted(root.rglob("*.py"))
            if py.name not in _FIXTURE_FILES and write_points(py)[0]}


def _table_sets() -> dict[str, frozenset[str]]:
    return {str(r): frozenset(str(t) for t in (CAP.WRITE_SETS.get(r) or ()))
            for r in (*S.ROLES, S.CONDUCTOR_ROLE)}


def compare(*, declared: dict[str, frozenset[str]],
            actual: dict[str, dict[str, list[str]]]) -> dict[str, list[str]]:
    """两个方向的差（纯函数：判据 b 拿合成输入直接喂它）。

    返回 `{角色: [差…]}`，只含出问题的角色：
    - `漏登记`：源码里有写点、写集里没有（且不在 `OFF_SET_WRITES`）⇒ 漏算冲突；
    - `预留`：写集里有、源码里没有写点（且不在 `RESERVED_IN_SET`）⇒ 声明落后于实现。
    """
    bad: dict[str, list[str]] = {}
    for role, declared_tables in declared.items():
        got = actual.get(role) or {}
        written = set(got)
        off = {t for (r, t) in OFF_SET_WRITES if r == role}
        reserved = {t for (r, t) in RESERVED_IN_SET if r == role}
        missing = sorted(written - declared_tables - off)
        extra = sorted(declared_tables - written - reserved)
        rows = []
        for table in missing:
            rows.append(f"漏登记：`{table}` 有写点（{'; '.join(got[table][:3])}）"
                        f"但不在 WRITE_SETS[{role!r}] 里 ⇒ 并发轴会漏算这一张表的冲突")
        for table in extra:
            rows.append(f"预留：WRITE_SETS[{role!r}] 声明了 `{table}`，但源码里算不出写点"
                        f"（真有预留就登记到 RESERVED_IN_SET，并写清为什么）")
        if rows:
            bad[role] = rows
    return bad


# ============================================================ a 写集 == 实际写点
def test_a_the_write_set_equals_the_write_points() -> None:
    """a：逐角色 `实际写点 − 登记的不进写集 − 写集` 与 `写集 − 实际写点 − 预留` 都为空。"""
    got = scan()
    bad = compare(declared=_table_sets(), actual=got["roles"])
    assert not bad, (
        "写集与源码里的实际写点对不上（写集是并发轴的读数，漏一张表就漏算冲突）：\n"
        + "\n".join(f"[{role}]\n    " + "\n    ".join(rows)
                    for role, rows in sorted(bad.items())))


# ============================================================ b 双向反真空
def test_b1_a_new_write_point_turns_the_criterion_red(tmp_path: pathlib.Path) -> None:
    """b1：给某角色多写一张表而不改写集 ⇒ 必红（合成树走同一个扫描器 + 同一个比较函数）。"""
    pkg = tmp_path / "agent_a"
    pkg.mkdir()
    (pkg / "extra_write.py").write_text(
        "def sneaky(tx):\n"
        "    tx.upsert('statements', {})   # A 凭空多写一张别人的表\n",
        encoding="utf-8")
    got = scan(tmp_path)
    actual = got["roles"]
    assert "statements" in actual["A"], f"扫描器没看到合成写点：{actual['A']}"
    bad = compare(declared={"A": frozenset({"lit_candidates", "literature",
                                           "search_requests"})},
                  actual={"A": actual["A"]})
    assert "A" in bad and any("漏登记" in row and "statements" in row
                             for row in bad["A"]), bad


def test_b2_removing_a_written_table_from_the_set_turns_it_red() -> None:
    """b2：从写集里删一张实际在写的表 ⇒ 必红（真树 + 真的写集，只改一格）。"""
    got = scan()
    a_tables = set(got["roles"]["A"])
    assert "lit_candidates" in a_tables, "夹具前提崩了：A 的写点里没有 lit_candidates"
    declared = _table_sets()
    declared["A"] = declared["A"] - {"lit_candidates"}
    bad = compare(declared=declared, actual=got["roles"])
    assert "A" in bad and any("lit_candidates" in row and "漏登记" in row
                             for row in bad["A"]), bad


# ============================================================ c 写点文件全覆盖
def test_c_every_writing_file_is_registered() -> None:
    """c：每一个有写点的源文件都登记过归属（角色通道 / 明确的"不属于任何角色"）。"""
    unregistered = []
    for rel in sorted(files_with_write_points()):
        if rel in NOT_ROLE_CHANNELS:
            continue
        p = _AGENTFLOW / rel
        if any(_match(p, pattern) for pattern in WRITE_CHANNELS):
            continue
        unregistered.append(rel)
    assert not unregistered, (
        "这些文件里有写点，但既不在 WRITE_CHANNELS 里、也不在 NOT_ROLE_CHANNELS 里 ⇒ "
        "它们的写点落在判据之外（新开一个写模块必须登记归属）：\n  "
        + "\n  ".join(unregistered))


# ============================================================ d 扫描器不空
def test_d_the_scan_is_not_vacuous() -> None:
    """d：扫描器真的扫到了东西（否则"全绿"只是因为它什么都没看见）。"""
    got = scan()
    actual = got["roles"]
    empty = sorted(r for r, tables in actual.items() if not tables)
    assert set(empty) == set(), (
        f"这些角色一处写点都没扫到 ⇒ 要么它们真的只读（那就在 EMPTY_WRITE_SETS 里登记），"
        f"要么扫描器坏了：{empty}")
    # 本路的两格回归锁：A 的 lit_candidates、B 的 dependencies 必须被扫出来
    assert "lit_candidates" in actual["A"], sorted(actual["A"])
    assert "dependencies" in actual["B"], sorted(actual["B"])
    # `counters` 不该出现：它是 `tx.alloc_id` 在 store 内部写回的记账表，
    # 从来没有一处 `tx.upsert("counters", …)`。
    for role, tables in actual.items():
        assert "counters" not in tables, (role, sorted(tables))
    # 动态写点必须逐条登记（算不出 ≠ 空集）
    for rel, points in got["dynamic"].items():
        assert rel in _DYNAMIC_WRITE_POINTS, (
            f"{rel} 里有算不出表名的写点（{points[:3]}）却没有登记 ⇒ "
            f"算不出的写点必须显式登记，不许静默跳过")


# ============================================================ e 预留项自查
def test_e_reserved_entries_are_still_reservations() -> None:
    """e：登记为"预留"的表一旦真的被写了 ⇒ 必红（预留项不会变成永久借口）。"""
    got = scan()
    stale = []
    for (role, table), _why in RESERVED_IN_SET.items():
        if table in (got["roles"].get(role) or {}):
            stale.append(f"{role}.{table}")
    assert not stale, f"这些预留项其实已经有写点了 ⇒ 删掉登记、写进写集：{stale}"


def test_e2_off_set_entries_are_still_off_the_set() -> None:
    """e2：登记在 `OFF_SET_WRITES` 里的 (角色, 表) 必须真的出现在写点里。

    反向的那一半：登记成"不进写集"、实际却一处写点都没有 ⇒ 那条登记是假的，
    会掩盖"这张表到底谁写"的读数。
    """
    got = scan()
    stale = [f"{role}.{table}" for (role, table) in OFF_SET_WRITES
             if table not in (got["roles"].get(role) or {})]
    assert not stale, f"这些 OFF_SET_WRITES 登记找不到对应写点（登记是假的）：{stale}"


# ============================================================ f 函数级通道自查
def test_f_function_channels_are_real() -> None:
    """f：`FUNCTION_WRITE_CHANNELS` 的每一条都真的能点到"那个文件里的那个函数"。

    三个方向：① 键里的文件存在、函数存在且真有字面量写点；② 那些写点真的落进了
    登记角色的扫描结果（不是只写在表里）；③ 函数级通道命中的证据行不再算给
    文件级通道的角色（独占语义：否则"谁写这一行"会有两个答案）。
    """
    got = scan()
    assert FUNCTION_WRITE_CHANNELS, "函数级通道表是空的 ⇒ 这一条没有对象（反真空）"
    for key, (roles, _why) in FUNCTION_WRITE_CHANNELS.items():
        rel, _, func = key.partition("::")
        assert rel and func, f"键的形态必须是 `<路径>::<函数名>`：{key!r}"
        path = _AGENTFLOW / rel
        assert path.is_file(), f"函数级通道指向的文件不在盘上：{rel}"
        func_tables = function_write_points(path).get(func) or {}
        assert func_tables, f"{rel} 里找不到有字面量写点的顶层函数 {func!r}"
        for role in roles:
            assert role in got["roles"], f"函数级通道登记了不存在的角色 {role!r}"
            for table, where in func_tables.items():
                evidence = got["roles"][role].get(table) or []
                assert all(w in evidence for w in where), (
                    f"{key} 的写点 {where} 没有落进 {role} 的扫描结果"
                    f"（{role}.{table} 现算：{evidence}）")
        # ① 的独占那一半：同一条证据不能再算给文件级通道的角色
        file_roles = set()
        for pattern, (owners, _why2) in WRITE_CHANNELS.items():
            if _match(path, pattern):
                file_roles.update(owners)
        for role in sorted(file_roles - set(roles)):
            for table, where in func_tables.items():
                evidence = got["roles"][role].get(table) or []
                assert not (set(where) & set(evidence)), (
                    f"{key} 的写点 {where} 同时算给了文件级通道的 {role} ⇒ "
                    f"同一处写点有两个主人（{role}.{table}：{evidence}）")



if __name__ == "__main__":          # pragma: no cover - 手工跑这一份时用
    raise SystemExit(pytest.main([__file__, "-q"]))
