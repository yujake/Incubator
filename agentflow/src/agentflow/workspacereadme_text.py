# -*- coding: utf-8 -*-
"""README 的文案表：每个系统路径 / 每张台账表 / 每个目录 / 每族运行期文件写什么。

## 为什么单独一份

`workspacereadme.py` 到 890 行，越过 800 行软基线（业主铁律：体量基线一格不许抬 ⇒
只能拆）。这里只放「写什么」（逐目录 / 逐文件的描述文案表），宿主只做「怎么渲染、
怎么核、怎么落盘」。「行为逐字节等价」：拆前 / 拆后同一工作区渲染出的 `README.md`
sha256 相同（探针 `temp/close-mech/render_sha.py`；两次读数写在同一目录的报告里）。

## 三张表的口径（与宿主共用）

- `SYSTEM_NOTES` / `ROOT_FILE_NOTES` 的键来自 `projects.system_paths()` 与
  `wellformed.naming.ROOT_FILES` 的现算结果，缺一项 ⇒ `DescriptionMissing`；
- `TABLE_PURPOSE` / `TABLE_WRITER` 的键来自 `schema.TABLES`；
- `DIR_INTROS` / `RUNTIME_ROWS` 的键来自 `wellformed.naming.A_TOP_DIRS`。

宿主 `_system_entry` / `_runtime_rows` / `_root_rows` 在渲染前逐项核对这几张表，
本模块不读盘、不 import 产品内其它模块。
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = [
    "Entry",
    "RuntimeRow",
    "SYSTEM_NOTES",
    "TABLE_PURPOSE",
    "TABLE_WRITER",
    "DIR_INTROS",
    "RUNTIME_ROWS",
    "ROOT_FILE_NOTES",
]


@dataclass(frozen=True)
class Entry:
    """一个系统路径的文案：一句话 + 覆盖/删除/写者三格。"""

    what: str
    overwritten: str
    deletable: str
    writer: str


@dataclass(frozen=True)
class RuntimeRow:
    """跑起来之后才会出现的一族文件：形态 / 格式 / 谁写 / 追加还是覆盖。"""

    shape: str
    format: str
    writer: str
    lifecycle: str


# ---------------------------------------------------------------- 系统路径文案
#
# 键 = `projects.system_paths()` 现算出来的工作区相对路径（POSIX，无尾斜杠）。
# 缺一项 => DescriptionMissing。`data/*.json` 那 16 张表不在这里：它们的文案由
# `TABLE_PURPOSE` / `TABLE_WRITER` 加上 `schema.TABLES` 现算（见宿主的表条目渲染）。

SYSTEM_NOTES: dict[str, Entry] = {
    "data": Entry(
        what="系统数据根目录：JSON 行表、事件流、号段寄存器与写者锁都住在这里",
        overwritten="初始化只补缺；已存在的表一个字节都不覆盖",
        deletable="不能单独删某一张表当没事：整个 data/ 删掉等于清空台账，"
                  "下次 init 会补空表但历史没了",
        writer="store.Store 与各动作的表写入（store.tx）",
    ),
    "library": Entry(
        what="已登记文献书架：一篇文献一个号目录（library/<文献号>/<原文件名>）",
        overwritten="只增不改：登记之后原来的文件不覆盖",
        deletable="可以删，但等于丢掉那一份已登记文献；台账里那一行还在，"
                  "读侧会报文件缺失",
        writer="A 的收录动作（locallib 落盘）",
    ),
    "work": Entry(
        what="草稿区：角色写的手稿底稿与交接账本（work/<角色>/）",
        overwritten="新稿另起名字；同名文件由写口自己拦，不会静默覆盖",
        deletable="可以删（草稿不是台账），但别删 work/handoffs.jsonl 这类仍在用的账本",
        writer="各角色的写口（A/C/D/F 的草稿、agent_loop 的交接）",
    ),
    "data/.locks": Entry(
        what="写者锁目录：表锁与写者锁的锁文件住在这里（点开头，不是表）",
        overwritten="锁文件由 filelock 就地更新；不是内容文件",
        deletable="进程都退出时可以整个删（死锁文件是可安全删除的）",
        writer="store 的 _writer_lock / tx 的表锁",
    ),
    ".agentflow-workspace": Entry(
        what="工作区标记：写了它就是按本框架初始化过的工作区",
        overwritten="初始化只在它缺失时写；已存在不改",
        deletable="不建议删：删掉之后重名路径会被当成读不出是谁写的，"
                  "下次初始化可能要你确认一次",
        writer="projects.ensure_initialized / startup.init_workspace",
    ),
    "data/counters.json": Entry(
        what="号段寄存器：schema_version 与各表已经发到几号",
        overwritten="初始化只补缺；事务提交按 max(盘上值, 缓存值) 合并，不回退",
        deletable="不建议删：删了等于丢掉号段水位，下一次发号可能重用历史号",
        writer="store.set_counters / store.alloc_id / 事务提交",
    ),
    "data/events.jsonl": Entry(
        what="store 事件流：每次提交的一批事件（只追加，不删行）；继承落盘在一批里追加 `inherit_baseline` 锚点（五表主键集 / 最终 counters / schema_version），`init --force` 旋转前旧日志封存到 `data/archive/reset/`",
        overwritten="只追加；已有行不覆盖（`init --force` 是显式旋转：旧日志封存后换 0 字节）",
        deletable="不建议删：store.rebuild 靠它重建表；删了等于丢掉事务历史；继承工作区缺锚点会让 rebuild fail-closed",
        writer="store._append_events / inherit_land（锚点）/ store.init(force) 旋转",
    ),
}

# ---------------------------------------------------------------- 台账表文案
#
# 键 = `schema.TABLES` 的表名（不是手写的表清单：清单本身来自 schema.TABLES）。
# 缺一项 => DescriptionMissing。

TABLE_PURPOSE: dict[str, str] = {
    "search_requests": "检索请求台账：一次检索请求一行",
    "literature": "已登记文献：一篇文献一行，带出处与去重键",
    "relations": "概念之间的关系与逐字引文：一条关系一行",
    "research_questions": "研究问题台账：一个问题一行",
    "conjectures": "猜想台账：猜想是独立对象，一行一条",
    "analysis_reports": "C 的分析报告登记：一份报告一行",
    "reprocess_requests": "返工请求台账：一条请求一行",
    "experiments": "实验与数值证据：一次实验一行",
    "attack_plans": "F 的攻坚计划：一个计划一行",
    "documents": "成文台账：论文/报告的成文与审校状态",
    "dependencies": "命题的依赖边：一条依赖一行",
    "statements": "命题与概念台账：一条命题（或概念）一行",
    "review_findings": "H 的审校发现：一条发现一行",
    "tasks": "台账号与派活/回执行：一项任务一行",
    "usage_ledger": "每一笔模型花销：一次调用一行",
    "lit_candidates": "检索候选：判收之前先落在这里",
}

TABLE_WRITER: dict[str, str] = {
    "search_requests": "A 的检索编排与 M 的派活（store.tx）",
    "literature": "A 的收录动作（locallib / 检索入库）",
    "relations": "B 的 run_once 与 D 的补充",
    "research_questions": "D 的研究循环",
    "conjectures": "E/F/B 经 conjectureledger 登记",
    "analysis_reports": "C 的 analysis.register_report",
    "reprocess_requests": "B/D 经秘书提出的返工",
    "experiments": "E 的 run_experiment、F/L 的实验写口",
    "attack_plans": "F 的攻坚计划写口",
    "documents": "G 的 doc.build_document 与 H 的审校状态",
    "dependencies": "B 收录（秘书的命题写口）",
    "statements": "B 经秘书（secretary_statement）",
    "review_findings": "H 的 review.* 写口",
    "tasks": "M/秘书/各角色（conductor）",
    "usage_ledger": "模型网关（tokenmeter）",
    "lit_candidates": "A 的 lit.stage_add",
}

# ---------------------------------------------------------------- 目录一句话
#
# 键 = `wellformed.naming.A_TOP_DIRS`（布局规范的唯一来源）。缺一项 => DescriptionMissing。

DIR_INTROS: dict[str, str] = {
    "data": "系统的台账区：JSON 行表、事件流、号段寄存器与写者锁。",
    "sessions": "按会话落的事件流：一趟研究里发生过什么，一行一条。",
    "runs": "每趟运行的检查点、缓存档位与停止信号记录。",
    "library": "已登记的文献书架：一篇文献一个号目录。",
    "manuscripts": "正文手稿：按角色分目录，一族一套稿号。",
    "work": "草稿区：角色写的底稿与交接账本。",
    "notes": "逐实例的草稿本：角色的短笔记。",
    "code": "脚本与 Lean 源码：实验脚本与形式化代码。",
    "out": "框架产物区：报告、论文包、时钟状态与各类运行期台账。",
    "reference": "用户投放的可靠参考文献：原样放着，框架不解析、不改。",
    "source": "用户给的论文源：例如 source/main.tex。",
    "downloads": "下载中间态：检索阶段落下的文件，收编后搬走。",
    "verifications": "V 的复核台账：命题一条流水、待签载体一份、审校稿。",
    "doc-signatures": "H 的文档签名快照：一份文档一次签名一条。",
    "index": "派生索引：index/run-index.json，可以随时重建。",
    "projects": "多项目根：projects/<项目名>/ 下每一个都是独立工作区。",
}

# ---------------------------------------------------------------- 运行期文件
#
# 键 = `wellformed.naming.A_TOP_DIRS`。每个目录至少一行；缺一项 => DescriptionMissing。
# `manuscripts` / `out` 两族由真身现算（见宿主 `_manuscript_rows` / `_paper_rows`），
# 不在这张静态表里。

RUNTIME_ROWS: dict[str, tuple[RuntimeRow, ...]] = {
    "data": (
        RuntimeRow(
            shape="上列 16 份 `data/<表名>.json` 的 rows",
            format="行表：`{\"schema_version\": 2, \"rows\": [...]}`，一行一个对象；"
                   "每行的键见上列各表的那一条",
            writer="各动作经 store.tx 写入；store.rebuild 可从 data/events.jsonl 重建",
            lifecycle="追加/更新单行，不整表重写；只有 init --force 才清空重写"),
        RuntimeRow(
            shape="`data/events.jsonl`",
            format="JSONL：一行一个事件，键 `seq` / `ts` / `batch` / `op` / `table` / "
                   "`row`（op 取 upsert / delete / commit / info / corrupt / inherit_baseline）",
            writer="store._append_events / inherit_land 锚点",
            lifecycle="只追加，不删行；init --force 旋转：旧 events 先封存 data/archive/reset/<ts>-<pid>/ 再换 0 字节"),
    ),
    "runs": (
        RuntimeRow(
            shape="`runs/agent-<角色>-<会话号>.json`",
            format="JSON：这一趟的步检查点，键含 `role` / `task` / `step` / "
                   "`stop_reason` / `spend` / `prompt_cache` / `started_at` / `end_ts`",
            writer="agent_loop.save_run_checkpoint",
            lifecycle="每步覆盖同一份检查点（续跑靠它）"),
        RuntimeRow(
            shape="`runs/<角色>-<时间戳>-<序号>.json`",
            format="JSON：被召唤那一趟的运行记录",
            writer="agent_loop._write_run_artifact",
            lifecycle="一趟一份，不覆盖"),
        RuntimeRow(
            shape="`runs/cache-active-<会话号>.json`",
            format="JSON：缓存档位记录",
            writer="cachectl.record_active_run",
            lifecycle="按会话覆盖"),
        RuntimeRow(
            shape="`runs/<pid>.pid`、`runs/interrupt-history.jsonl`、`runs/stop-closed.jsonl`",
            format="pid 是单个数字文本；两份 JSONL 一行一个停止事件",
            writer="stopctl",
            lifecycle="pid 随进程生灭；两份 JSONL 只追加"),
    ),
    "library": (
        RuntimeRow(
            shape="`library/<文献号>/<原文件名>`",
            format="原文文件原样保存（PDF / TeX / 文本等，后缀与登记时一致）；"
                   "号目录名是文献号（6 位）",
            writer="A 的收录动作（locallib）",
            lifecycle="登记后不覆盖；删目录等于丢这一份，台账那一行会报文件缺失"),
    ),
    "work": (
        RuntimeRow(
            shape="`work/<角色>/<草稿名>`",
            format="Markdown 底稿（族名见 manuscripts 一节；这里放的是未定稿）",
            writer="A/C/D/F 的草稿写口",
            lifecycle="新稿另起名字；同名由写口拦"),
        RuntimeRow(
            shape="`work/handoffs.jsonl`",
            format="JSONL：一行一次交接",
            writer="agent_loop 的交接账",
            lifecycle="只追加"),
    ),
    "notes": (
        RuntimeRow(
            shape="`notes/<角色>[-<实例>].md`",
            format="Markdown 短笔记：一行一条",
            writer="agent_loop.write_note",
            lifecycle="追加；同一实例共用一份"),
    ),
    "code": (
        RuntimeRow(
            shape="`code/<名>.py`、`code/<名>.lean`",
            format="可执行脚本 / Lean 源码（文本）",
            writer="E 的实验脚本、F/L 的源码写口",
            lifecycle="新文件按名落；同名由写口拦"),
    ),
    "reference": (
        RuntimeRow(
            shape="`reference/<用户文件名>`",
            format="用户给什么就是什么（PDF / TeX / 文本…），框架不解析、不改名",
            writer="用户（或 --seed-literature 的种子投放）",
            lifecycle="框架不动它；要收编进 library/ 得由 A 按声明另外落"),
    ),
    "source": (
        RuntimeRow(
            shape="`source/main.tex`",
            format="TeX 源文（用户给的论文源）",
            writer="用户或 B 的读稿路径",
            lifecycle="只读使用，不在原地改"),
    ),
    "downloads": (
        RuntimeRow(
            shape="`downloads/<名>`",
            format="下载下来的原始字节（文件名由 fetch 层给）",
            writer="fetch / search 的下载通道",
            lifecycle="中间态：收编之后搬走，可清理"),
    ),
    "verifications": (
        RuntimeRow(
            shape="`verifications/<命题号>.jsonl`",
            format="JSONL：一行一次审校，键含 `verification_id` / `verdict` / "
                   "`proof_sha256` / `unresolved_errors` / `reviewed_by` / `at`",
            writer="V 的 verify_proof",
            lifecycle="只追加：一次审校一行，不覆盖历史"),
        RuntimeRow(
            shape="`verifications/pending/<载体 sha>.jsonl`",
            format="JSONL：一行一次待签/已签的载体记录，键含 `verification_id` / "
                   "`verdict` / `proof_sha256` / `issued_anchor` / `at`",
            writer="V 的 record_pending_sign",
            lifecycle="追加；同一载体的签按行序认最后一签"),
        RuntimeRow(
            shape="`verifications/reviews/v-review-<6位号>.md`",
            format="Markdown 审校稿（V 的逐条判词）",
            writer="vreviews",
            lifecycle="一份审校稿一个号，不覆盖"),
    ),
    "doc-signatures": (
        RuntimeRow(
            shape="`doc-signatures/<文档号>-<16位hash>-<序号>.json`",
            format="JSON 快照：文档签名那一刻的正文 hash 与签名读数",
            writer="signatures",
            lifecycle="一份签名一份快照，不覆盖"),
    ),
    "index": (
        RuntimeRow(
            shape="`index/run-index.json`",
            format="JSON 派生索引（会话号 → 每趟读数）；版本不认识就重建",
            writer="sessions.rebuild_run_index / conductor.run_index_rebuild",
            lifecycle="整体重写；可删可重建"),
    ),
    "projects": (
        RuntimeRow(
            shape="`projects/<项目名>/`",
            format="每个子目录都是一个独立工作区（根上同样有本 README 描述的那套文件）",
            writer="projects.create_project / adopt_project",
            lifecycle="只增不删；项目名只增不复用"),
    ),
}

# ---------------------------------------------------------------- 根上的运行期文件
#
# 键 = `wellformed.naming.ROOT_FILES` 里不在 `system_paths()` 的那些名字。
# 缺一项 => DescriptionMissing。`.agentflow-workspace` 在 SYSTEM_NOTES 里，
# 不在这张表里重复。

ROOT_FILE_NOTES: dict[str, Entry] = {
    "ARTIFACTS.jsonl": Entry(
        what="产出归属台账：一行一份产物（路径 / sha256 / 字节数 / 生产者）",
        overwritten="只追加；同一路径再登记会追加新行",
        deletable="可以删，但等于丢掉产出来源；删除登记不会删产物本身",
        writer="artifacts.record（各写口登记自己写的文件）",
    ),
    "DOC-SIGNATURES.jsonl": Entry(
        what="文档签名台账：一行一次文档签名",
        overwritten="只追加",
        deletable="不建议删：签名快照与它对不上，H 的签名历史就断了",
        writer="signatures",
    ),
    "RELIABLE-REFERENCES.json": Entry(
        what="用户声明的可靠参考文献清单：{\"paths\": [...], \"verbatim\": \"用户原话\"}",
        overwritten="由声明写口整体重写（写之前先读旧值）",
        deletable="可以删，但删了等于没有声明：未声明的文件一份都不许入库",
        writer="locallib 的声明写口（用户/主控记下用户点名）",
    ),
    "budget.json": Entry(
        what="预算寄存器：{\"total_usd\", \"updated_at\", \"added\": [...]}，"
              "added 里一笔是 {\"kind\", \"usd\", \"by\", \"at\", \"note\"}",
        overwritten="显式设额度时整体重写；追加历史保留在 added 里",
        deletable="可以删，但等于丢掉额度与追加历史；下一次按缺省额度跑",
        writer="budget.write_initial / budget.add_usd",
    ),
    "web-actions.jsonl": Entry(
        what="网页动作审计：一行一次用户动作（谁在哪个页面做了什么）",
        overwritten="只追加",
        deletable="可以删，但网页审计面会少一段历史",
        writer="webui.audit",
    ),
    "AGENT-PROFILES.md": Entry(
        what="角色配置快照（Markdown）：这一份是给人读的档案，不是台账",
        overwritten="按当前配置整体重写",
        deletable="可以删，下次用到时会按当前配置重新生成",
        writer="agent_prompts（配置导出）",
    ),
    ".agentflow-stop": Entry(
        what="停止信号：文件在就表示用户要求停",
        overwritten="停止/清除时创建或删除",
        deletable="删掉等于撤销停止请求（正常恢复方式）",
        writer="stopctl",
    ),
}
