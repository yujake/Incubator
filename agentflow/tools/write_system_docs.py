"""把十个角色与协作系统各主要组件写成两份给人读的文档。

为什么是生成而不是手写（这是本文件存在的唯一理由）：
角色的职责 / 边界 / 官能轻重 / 边 / 写集 / 动作表 / 工具面，全部已经在代码里有一处真身
（`agentflow.specs.*` 的 `SPEC` 与 `ACTIONS`、`capabilities` 的四张表、`tools.build_registry`）。
手写一份介绍文档，第一次写时是对的，第三次改权限面之后它就变成「看着有、其实在说谎」的文档 ——
而这恰好是 FC-27 那一类事故的形态。所以：

- 文档由代码现算：`python tools/write_system_docs.py`
- 判据 `tests/test_system_docs_are_generated.py` 会重跑一遍并逐字节比
- 组件那一节是手写的表（功能与实现细节没有单一真身），但表里点名的符号
  由同一条判据逐个核存在性：符号没了，文档就红。

用法：
    python -B tools/write_system_docs.py             # 生成 / 更新两份文档
    python -B tools/write_system_docs.py --check     # 只比对（CI 与判据用），不一致 => 退出码 1
"""

from __future__ import annotations

import argparse
import pathlib
import re
import sys
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

ROLE_GUIDE = ROOT / "docs" / "ROLE-GUIDE.md"
COMPONENTS_DOC = ROOT / "docs" / "SYSTEM-COMPONENTS.md"


def _subcommand_count() -> int:
    """现算子命令数（与 `build_parser()` 同源）。

    为什么现算而不是手写：这句是手写组件表里唯一会随 CLI 变的数字 —— 它已经漂过一次
    （手写 29，盘上 30）。表里其它数字都由注册表现算，这一格也交给现算才不会再被漏掉。
    """
    from agentflow import cli

    parser = cli.build_parser()
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return len(action.choices)
    return 0

#: 生成文档里点名的判据文件形态（组件表第 6 格那一列，以及页首那种"重新生成就红"的指路）。
TEST_REF_RE = re.compile(r"tests/test_[A-Za-z0-9_]+\.py")


class DocReferenceError(RuntimeError):
    """生成器拒绝把一条指向不存在判据文件的引用写进文档。"""


def test_reference_problems(text: str, *, root: pathlib.Path | None = None) -> list[str]:
    """`text` 里点名的每个 `tests/test_*.py` 中，不在盘上的那些（排好序）。

    `tests/` 不随仓库交付（2026-11-21 业主裁定），所以目录不存在时整条检查跳过：
    干净 clone 里两份文档照样能生成 —— 这条自检只依赖"文件存在性"，不读 tests 的内容，
    也不把"没交付的判据"当成"文档坏了"（否则别人拿到仓库时文档会因为本机判据而失效）。
    """
    base = ROOT if root is None else root
    if not (base / "tests").is_dir():
        return []
    return sorted({ref for ref in TEST_REF_RE.findall(text) if not (base / ref).is_file()})


def assert_test_references_exist(name: str, text: str) -> None:
    """生成侧的牙：判据文件不存在 ⇒ 报错，而不是把一条死链写进文档。

    2026-11-21 DOCFIX2 在 `docs/SYSTEM-COMPONENTS.md` 里修掉五个从未在盘上的文件名
    （`tests/test_store.py` / `test_schema_vocabulary.py` / `test_four_dynamic_checks_are_wired.py` /
    `test_llmseam.py` / `test_webui_reads_nothing_else.py`）；那一格此前没有任何判据守着，
    所以死链能长期绿着。这条自检让下一次重生成时当场报错，而不是安静地写出死链。
    """
    problems = test_reference_problems(text)
    if problems:
        raise DocReferenceError(
            f"{name} 点名的判据文件不在盘上：{'、'.join(problems)} —— "
            "把生成器里那一格改成现盘存在的 tests/*.py 再重生成（不要在文档里写死链）。"
        )


#: 角色的阅读顺序（M 永远最后，它是主控）。
ROLES: tuple[str, ...] = ("A", "B", "C", "D", "E", "F", "G", "H", "V", "L", "M")

#: 官能那七个词的名字（`emphasis` 的键，顺序按从感知到判断）。
FACULTIES: tuple[str, ...] = (
    "眼睛", "耳朵", "脑子", "手", "能讨论", "高观点", "能互动", "能思辨", "敢创新", "有品味",
)

#: 各角色主要读写的文档 / 目录。这一段没有单一真身（它是「东西落在哪」的地图），故手写。
ARTIFACTS: dict[str, tuple[tuple[str, str, str], ...]] = {
    "A": (
        ("`data/search_requests.json`", "写", "领跑一条请求、把结局与错误写回该行（claimed / outcome / last_error）"),
        ("`data/literature.json`", "写", "登记文献行（按内容 sha256 幂等）"),
        ("`library/<编号>.pdf` 与 `library/<编号>.txt`", "写", "下载的原文与抽取出的纯文字稿"),
        # 2026-11-22 DOCREG：`concepts` 表早已并进 `statements`（`SCHEMA_VERSION=2` 的
        # 全部含义），`data/concepts.json` 在新工作区里根本不存在 —— 再把它写成
        # "A 不写的那份文件"等于让读者去找一个盘上没有的文件。
        ("`data/statements.json`（概念行住它的 `kind=\"concept\"` 那一档）与 `data/relations.json`",
         "不写", "抽概念、建关系是 B 的活"),
    ),
    "B": (
        ("`data/statements.json`", "写", "登记命题（含 kind / grade；概念行也住这张表的 `kind=\"concept\"` 那一档）"),
        ("`data/relations.json` / `dependencies.json`", "写", "关系与依赖面"),
        ("`data/conjectures.json`", "写", "收录成功之后把「这条命题已进命题台账」记进猜想台账（既有行不动 / 没有就落一行）"),
        ("`data/literature.json`", "写", "给文献补概念与摘要"),
        ("`data/tasks.json`", "只读", "看派给它的活与回执"),
    ),
    "C": (
        ("`data/statements.json`", "只读", "梳理命题之间的链：谁是前提、谁被谁用"),
        ("`data/relations.json`", "只读", "读关系图，找断裂与循环"),
        ("`data/dependencies.json`", "写", "把梳理出的依赖面写回（经秘书代理）"),
    ),
    "D": (
        ("`data/research_questions.json`", "写", "立问题、追进度、记失败原因"),
        ("`data/conjectures.json`", "只读", "读产出侧记进来的命题；D 不立项临时命题，也没有 `register_conjecture` 这个动作（2026-11-13 裁定）"),
        # 2026-11-22 DOCREG：盘上没有 `attack_rounds.json` 这份文件 —— 每轮进展住在
        # `attack_plans` 行里的 `rounds` 那一格（`attackround.py` 只解析一轮，不落文件）。
        ("`data/attack_plans.json`（含 `rounds` 每轮进展）", "写", "攻坚计划与每轮进展（经 `attack.*` 工具）"),
        # D 只提供想法，证明的落稿与拿签归 F：`out/proofs/` 是 D 的
        # 攻坚过程记录，不是证明稿的落点 —— 这一格与新口径逐字一致（判据
        # `tests/test_system_docs_are_generated.py::test_the_attack_record_permission_...`）。
        ("`out/proofs/*.md`", "写",
         "攻坚过程记录：`## 思路` / `## 依赖面参考`；带 `## 证明` 节 ⇒ 受控拒"
         "（`reserved_framework_artifact`），要落稿就派 F"),
        ("`manuscripts/D/RESEARCH.md` 与 `manuscripts/D/d-research-<号>.md`", "写",
         "研究记忆（七节，先读后改）与交给 B 的研究报告（`write_report` 渲染）"),
    ),
    "E": (
        ("`data/experiments.json`", "写", "数值实验行：脚本、参数、读数、退出码、复现命令"),
        ("`data/conjectures.json`", "写", "`run_experiment` 落实验行的同一个事务里把这条命题记进猜想台账（`conjectureledger.register`）"),
        ("`out/exp/*`", "写", "实验产物（脚本与输出）"),
        ("`data/statements.json`", "只读", "读被判定的东西；改判档不由 E 做"),
    ),
    "F": (
        # 2026-11-22（B2b-2 的落点迁移）：证明稿按角色分目录落在 `manuscripts/F/`，
        # 旧落点 `reports/` 只被读侧当"老盘上的稿"认（`fs_tools._f_manuscript_dirs`）。
        # 判据 `tests/test_system_docs_are_generated.py::test_the_attack_record_permission_...`
        # 第 ③ 条钉的就是这一格与 V 那一格的逐字路径。
        ("`manuscripts/F/f-proof-*.md`", "写",
         "证明正文（框架渲染：`## 命题` / `## 证明` / `## 依赖`；由 `F.step` 的 proof 动作落）"),
        ("`data/conjectures.json`", "写", "落稿那一刻把「我提出过这条」记进猜想台账（`attack.step` / `conjectureledger.register`）"),
        ("`data/statements.json`", "只读", "确认要证的是哪一条"),
        ("`data/dependencies.json`", "不写", "依赖边由 B 读你手稿里的 `## 依赖` 三列表登记（`used_by=\"stmt:<命题号>#pN\"`）；你不直接写这张表"),
    ),
    "G": (
        ("`out/package/main.tex` 与 `out/package/*.md`", "写", "论文正文与报告"),
        ("`out/package/ACCEPTANCE.md`", "写", "验收表（P1–P11 逐条判据名 / 结论 / 读数）"),
        ("`data/statements.json`", "只读", "只能引用已签住的结论"),
    ),
    "H": (
        ("`out/report/*.md`", "写", "审稿意见与 G1–G15 门的读数"),
        ("`out/package/*`", "只读", "被审的稿件（H 只出意见与门读数）"),
        ("`data/*.json`", "只读", "一致性检查（gates.py 的十五道门读这些表）"),
    ),
    "V": (
        ("`data/verifications/<命题号>.jsonl`", "写", "每次审校一行（判决 / 发现项 / 引用核实 / 批注）"),
        ("`manuscripts/F/f-proof-*.md`（以及 `manuscripts/E/e-proof-*.md` / `manuscripts/B/b-proof-*.md`）", "只读", "被审的证明正文"),
        ("`data/statements.json`", "只读", "被审命题的档位与依赖"),
    ),
    "L": (
        ("`out/formal/*.lean`", "写", "形式化草稿（formal.formalize）"),
        ("`data/experiments.json`", "写", "形式化那一行（formal.record；写集只有 experiments）"),
        ("检查器（Lean / Coq / Isabelle）", "只读", "formal.check_formal 经桥接层让检查器判"),
    ),
    "M": (
        ("`out/secretary/roster.jsonl` 与 `relay.jsonl`", "写", "名册与转发台账"),
        ("`out/clock/state.json` 与 `wake.json`", "写", "计时器簿记与唤醒标记"),
        ("`out/report/STATUS-*.md`", "写", "状态报告"),
        ("`data/*.json`", "只读", "M 不写领域表：它的写面是编排状态（台账行、取消信号、停止回执）"),
    ),
}

#: 组件表：(名字, 模块, 一句话功能, 实现细节, 主要落点, 守着它的判据)。点名的符号由判据核存在性。
#:
#: 第 6 格（判据）登记的是现盘存在的 `tests/*.py`。这一格现在有两道防线：
#: ① 生成侧：`render_components()` 末尾的 `assert_test_references_exist()` 逐个核
#:    `is_file()`，不存在就抛 `DocReferenceError` 且两份文档都不写（`tests/` 不在盘上
#:    时整条自检跳过 —— tests 不随仓库交付，干净 clone 里文档照样能生成）；
#: ② 判据侧：`tests/test_system_docs_point_at_real_test_files.py` 用独立的正则扫两份
#:    产物，塞假文件名必红。此前（2026-11-21 DOCFIX2 之前）没有这两道防线，
#:    `test_release_all.py` 的 `_DOC_TEST_REF_DOCS` 只含 `DEVELOPMENT.md` / `README.md` /
#:    `DESIGN-TOOLS.md` / `NOAI-REVIEW-REGISTER.md`，不含本文件生成的两份文档，于是
#:    五个从未在盘上的旧名（`test_store.py` / `test_schema_vocabulary.py` /
#:    `test_four_dynamic_checks_are_wired.py` / `test_llmseam.py` /
#:    `test_webui_reads_nothing_else.py`）长期绿着。DOCFIX2 已把它们换成现盘真实的判据文件。
#:    2026-11-22 ARCHIVE2：上面点名的 `DESIGN-TOOLS.md` / `NOAI-REVIEW-REGISTER.md` 两份
#:    已按业主指令退役到 `draft/archive-*`；`_DOC_TEST_REF_DOCS` 按现盘重钉为
#:    `DEVELOPMENT.md` / `README.md` / `docs/SYSTEM-INTRO.md`（新成员承接同一作用）。
COMPONENTS: tuple[tuple[str, str, str, str, str, str], ...] = (
    (
        "装配与运行入口",
        "src/agentflow/host.py",
        "把一个角色装配成能跑的东西：注册表、模型缝、工作区、工具面。",
        "build_registry 造工具面（按 roles 过滤）；build_role_registry 按角色裁面；"
        "specs 里声明的 AgentSpec.build 工厂把实现类实例化；main 是 run-agent 的落点。",
        "读 specs 与 capabilities 与 tools.build_registry；写工作区 data 与 out",
        "tests/test_host_wiring.py",
    ),
    (
        "角色循环",
        "src/agentflow/agent_loop.py",
        "一拍一拍地问模型下一步做什么，把工具调用变成真实副作用并留痕。",
        "run 是主循环：_deliver_mailbox 到 _pump_clock 到 ask_step 到 _do_tool（带 calling_as 身份）到 _park_gate；"
        "每步写一条事件，唤醒与计时走 clock。",
        "读 out/clock/state.json 与 data/tasks.json；写 data/events.jsonl 与 sessions/",
        "tests/test_agent_loop.py",
    ),
    (
        "编排（主控面）",
        "src/agentflow/conductor.py",
        "M 的那一面：派活、看树、销号、指导、状态报告。",
        "summon 与 summon_many（policy 判边与写集、scheduler 分波并发）、tree 与 stats 与 retire_ready、"
        "guide（沿秘书链逐跳）、reading_snapshot（一拍一份只读台账快照，作用域内写会抛）。",
        "读 data/tasks.json 与 out/secretary；写任务行与板项",
        "tests/test_conductor_tools.py、tests/test_conductor_read_snapshot.py",
    ),
    (
        "秘书（转达层）",
        "src/agentflow/secretary.py",
        "角色之间的传话与登记：名册、板项、转发链、秘书审稿。",
        "roster_view（在飞 / 待机 / 静默三态）、relay_out（逐跳转发，只有链尾读正文）、child_counts、"
        "judge（那次模型调用带稳定头 system）、apply_settlement（结算落盘加回读核对）。",
        "读 data/tasks.json 与 roster.jsonl；写 relay.jsonl 与板项行；"
        "面池 out/surfaces/<父>/<槽> 是子代理的沙箱根（归还不留空目录）",
        "tests/test_secretary.py、tests/test_guide_goes_down_the_secretary_chain.py",
    ),
    (
        "时钟",
        "src/agentflow/clock.py",
        "所有的等都在这里：等谁（事件）、等多久（时间）、上限到了怎么办，以及程序（子进程）的生命周期。",
        "TimerBook（out/clock/state.json）；到点判定 = 最小堆加每拍早退；等谁用 waiters_by_target 反查 "
        "加事件消账，再加 30 秒补偿对账；程序用 program_span 与 start_program 与 stop_program。",
        "写 out/clock/state.json 与 wake.json；读 data/tasks.json 判目标收口",
        "tests/test_clock_governs_all_timed_work.py、tests/test_the_clock_scales_with_the_book.py",
    ),
    (
        "存储（表与事务）",
        "src/agentflow/store.py",
        "所有领域表的唯一读写口：加锁顺序、事务、ID 分配、原子落盘、事件流。",
        "tx() 一笔事务（alloc_id 与 upsert 与 delete，提交时追加事件）；_atomic_write（临时文件加改名）；"
        "_load 有进程内缓存（键为路径加 mtime 与大小，写完即清）；LOCK_ORDER 固定加锁顺序。",
        "写 data 下的表、events.jsonl、locks",
        "tests/test_store_concurrency.py、tests/test_store_load_cache.py",
    ),
    (
        "表结构与词表",
        "src/agentflow/schema.py",
        "磁盘格式的契约：有哪些表、每行必填什么、受控词表取哪些值、版本号是多少。",
        "SCHEMA_VERSION、TABLES、各受控词表（VERDICTS 与 TASK_STATUSES 与 EVIDENCE_KINDS 与 GRADES 与 ITEM_STATES）、"
        "validate()（写入期校验，不过则整笔回滚）。",
        "被 store 与所有写侧读",
        "tests/test_schema.py、tests/test_vocab_census.py",
    ),
    (
        "工具层",
        "src/agentflow/tools/base.py",
        "一件工具长什么样：名字、摘要、参数模式、returns、副作用、外部性、roles、调用期角色判据。",
        "ToolSpec（声明）加 ToolRegistry（装配、for_role 结构性过滤、call 调用期判据）；"
        "@tool 装饰器把 handler 与声明绑在一起；只读角色在结构上拿不到写工具。",
        "被装配层与 conductor 与领域工具共用",
        "tests/test_tools_base.py、tests/test_tools_readonly_roles.py",
    ),
    (
        "能力面（矩阵）",
        "src/agentflow/capabilities.py",
        "A–H 调用矩阵的权威定义：谁能叫谁、每个角色能做哪些动作、每个动作写哪几张表。",
        "ALLOWED_EDGES 与 CAPABILITIES 与 WRITE_SETS 与 NON_SUMMONABLE 四张表由 specs 派生；"
        "assert_capabilities（显式调用，导入期不再自动跑）加 param_type_coverage（两层参数对账）。",
        "被 conductor 与 host 与 verify 读",
        "tests/test_capabilities_two_layer.py、tests/test_capabilities_audit_is_explicit.py",
    ),
    (
        "策略",
        "src/agentflow/policy.py",
        "把谁能让谁干活落成可执行的判定：边存在吗、写集冲突吗、参数接缝对不对。",
        "check_edge（forbidden_edge 与 unknown_role 等受控拒绝码）、waves_of（按写集分波并发）、check。",
        "被 conductor.summon 与 summon_many 读",
        "tests/test_policy.py、tests/test_depth_lock_is_six_and_fanout_is_not_depth.py、"
        "tests/test_concurrency_is_unlimited_by_default.py",
    ),
    (
        "角色声明",
        "src/agentflow/specs/",
        "每个角色的说明书：职责、边界、政策、立场、官能轻重、动作表、边、写集、实现类。",
        "每个 specs 下的模块导出 ACTIONS 与 SPEC（AgentSpec：brief 六格加 emphasis 与 local_notes 与 "
        "edges 与 write_set 与 needs 与 class_path）；specs 包的收表入口把它们收成四张表。",
        "被 capabilities 与 agentspec 与 agent_prompts 读",
        "tests/test_role_specs_complete.py、tests/test_role_specs_appendix_is_live.py",
    ),
    (
        "提示词",
        "src/agentflow/agent_prompts.py",
        "把角色声明、工具面、协作规则渲染成一次调用真正发出去的提示词，并管版本与摘要。",
        "role_prompt_registry（十一格）、prompt_text_problems（只读自检）、PROMPT_VERSION；"
        "稳定前缀（system）与易变事实（task 与台账读数）分开，前者进缓存。",
        "被 llmseam 与 agent_loop 读；被 warm_prompt_cache 预热",
        "tests/test_agent_prompts.py、tests/test_prompt_stability.py、tests/test_prompt_cache_warm.py",
    ),
    (
        "模型缝",
        "src/agentflow/llmseam.py",
        "模型调用的唯一缝：工具面怎么给模型、JSON 怎么解、失败怎么归类、超时怎么算。",
        "LlmSeam.ask 与 ask_json（带 system 与 tools）、ToolFace（ToolSpec 转 function-calling 形态）、"
        "_ROLE_SEAMS（逐角色默认缝，判据之间必须还原）。",
        "被 agent_loop 与各角色 core 读",
        "tests/test_llmseam_dotted_tool_names.py、tests/test_llmseam_charge_discipline.py、"
        "tests/test_host_wiring.py",
    ),
    (
        "证据链（签）",
        "src/agentflow/verifications.py",
        "一条证明到底签不签得住：判决三词的唯一真身、signs_bit3、引用核实、硬禁令读数。",
        "parse_verdict（落盘四或五格）、signs_bit3（判决加无未解决 error 加引用不挡加 gate 不挡）、"
        "review_standing、proof_review_gap、banned_markers_in（只报不判）。",
        "读写 data/verifications 下的编号文件",
        "tests/test_signing_never_lies.py、tests/test_v_checks_fs_citations.py",
    ),
    (
        "数值与穷举证明",
        "src/agentflow/numericproof.py",
        "数值与穷举那一档证据的判定：档位、上界与枚举量的读数、第三方签字。",
        "exhaustion_verdict（穷举判定）、bound_check（上界对枚举量，只作读数）、third_party_problems（B 的入库闸）、"
        "is_exhaustion_proof（这一行是不是 E 写的穷举证明 —— 结构判据，不读签名者）、"
        "is_signed_exhaustion（这一行**自称** V 已签 —— 缺陷信号，不是背书判据）、"
        "suspect_self_signed（拿不出签的穷举行——2026-12-14 起是账单：逐条 state / disposition / account，"
        "说清谁欠谁）、plan_self_endorsement（存量修复计划）、"
        "exhaustion_backing（V 对这份 E 报告真签过没有）的五结局："
        "signed 那一签判成立、签的就是现在这一份且那一行自己签得住 ⇒ 给背书；"
        "defective V 判了有毛病（或判成立但那一行签不住）⇒ 不给，要 E 修第几步；"
        "unsigned 台账里从来没有这一份的签 ⇒ 不给，要派 V 去审；"
        "stale 台账里有签但签的是旧版 ⇒ 不给，要按现在这一份重新送审；"
        "unchecked 没给根或台账读不出来 ⇒ 不给，是「没查成」不是「没签」。"
        "写侧只写 `signer_required=V` + `review_state=pending_review`——E 不许在行上写「V 已签」。",
        "读写 data/experiments.json 的证据字段",
        "tests/test_exhaustion_signature_is_not_self_declared.py、"
        "tests/test_t0_tier_and_exhaustion_proof.py、tests/test_b_third_party_signature_gate.py",
    ),
    (
        "收工门",
        "src/agentflow/closing.py",
        "一次运行能不能说完成：八格逐格三态加内容级验收读数（论文那一格不在门里，由 M 判断时机；"
        "2026-11-16 Q1 加的第 8 格是 literature_pending）。",
        "check_closing 跑 DEFAULT_CHECKS 八格（每格兜异常，抛了记 unknown 加原因）；"
        "ClosingReport（`m_says_done` = M 在 `m_verdict.met` 里说的那一句；"
        "`closing_verdict` 是**一份权威结论**：八格逐格 ∧ `m_says_done` ∧ "
        "`retire.complete` ∧ `programs_ok` ∧ 没有 blocker ⇒ `pass`/`fail`/`unknown` 三态，"
        "`can_close` 与 `machine_pass` 都从它派生（`None`/unknown = 没查成，不许读成通过）；"
        "任一格 unknown ⇒ 整份 unknown —— 业主 2026-10-09、2026-11-03 与 2026-11-19「要修根因」的裁定）；"
        "tri_state_exit_code（0 只在整份结论 pass 时给，fail ⇒ 1、unknown ⇒ 2）。",
        "读 data 与 out/package；CLI closing",
        "tests/test_closing_gate.py、tests/test_a_crashed_cell_is_unknown_not_a_traceback.py",
    ),
    (
        "门引擎",
        "src/agentflow/gates.py",
        "H 的 G1 到 G15：每道门一个函数、独立、可单独查询。",
        "GATE_IDS 与 run_all_gates 与 gate_verdict（fails 优先于 unknowns 优先于 missing 优先于 nas 优先于 accepted）："
        "不齐的检查集判 unverified，不许读成全绿。",
        "读被审文档与台账（只读）",
        "tests/test_gates.py、tests/test_coverage_gates.py",
    ),
    (
        "文献链",
        "src/agentflow/litstage.py",
        "文献从候选到入库的流水线：待新增列表三态、提交闸、重复登记、同槽补 relevance。",
        "admission_plan（require_judged：没判完整批一条都不许入库）、overlap_check（同槽补 relevance）、"
        "apply_settlement（结算加提交后回读核对）。",
        "写 data/literature.json 与 data/lit_candidates.json；"
        "归档写 data/archive/lit_candidates/（改名前的 data/lit_candidates/ 只读兼容）",
        "tests/test_pending_list_is_three_state.py、tests/test_literature_match.py",
    ),
    (
        "手稿与论文",
        "src/agentflow/manuscripts.py",
        "证明正文与论文的落盘形态，以及把 out/package/main.tex 编成 PDF。",
        "manuscripts（write 与 row_of 与 read_rows，带解析缓存）、depsection（三列依赖表解析；"
        "老盘带路径号那一列的四列仍读得回）、"
        "papermapping（论文到命题的对应表）、papercompile（xelatex 三遍，失败分类）。",
        "写 manuscripts/ 与 out/package；读 manuscripts/<角色>/*-proof-*.md（旧盘 reports/ 只读兼容）",
        "tests/test_manuscript_handoff.py、tests/test_paper_pack.py",
    ),
    (
        "读数与网页",
        "src/agentflow/readouts.py",
        "把台账读成给人看的读数（CLI stats、status-report、网页九页）。",
        "readouts.scan（一次读盘，四份读数共用）、errors 与 flow 与 cost 与 gates 四切面；"
        "webui 的 readers 与 writes（POST 端点，CSRF 与回环来源校验）。",
        "只读 data 与 out；写 out/report",
        "tests/test_readouts_are_the_single_shape.py、tests/test_webui_readers.py、"
        "tests/test_webui_writes.py",
    ),
    (
        "命令行入口",
        "src/agentflow/cli.py",
        f"四组入口（incubate / inspect / run / serve）加 {_subcommand_count()} 个子命令的薄壳（含 2026-10-27 新增的 interject）。",
        "build_parser（热调 5 到 7 毫秒）、main（把异常翻成退出码）、_envelope_state（读数外壳的三态）；"
        "命令实现都在别的模块，CLI 只做转发与打印。",
        "读所有模块；不写领域数据",
        "tests/test_cli_grouped_entry_points.py、tests/test_cli_json_contract.py",
    ),
    (
        "会话与错误统计",
        "src/agentflow/sessions.py",
        "把这一趟发生了什么读出来：会话记录、错误动作分类、成本。",
        "read_all_sessions（唯一会话读口）、compute_run_index（一次读盘算索引）；"
        "errorstats 的 error_action_stats 与 error_action_stats_from（吃已读记录）。",
        "只读 sessions/（工作区根）与 data/events.jsonl",
        "tests/test_run_index.py、tests/test_one_session_reader.py",
    ),
)


def _registry_build() -> Any:
    """按生产同源的装配造一次工具面（临时工作区；不碰仓库里的任何工作区）。

    为什么必须给 `store` 与 `workspace_root`：
    不给这两个依赖时 `fs_tools` / `research_tools` 会在 `build_registry` 里
    被跳过，而 `build_registry` 的既定契约是"跳过记进 `skipped`、不报错"——
    于是生成物安静地少若干件工具，`test_system_docs_are_generated` 却照样绿（它只比
    "盘上 == 现算"，两边一起错时它什么也不说）。`strict=True` 让"少装"当场抛；
    `_registry()` 另有一道显式检查，防止将来有人把 `strict` 去掉后又退回静默。

    为什么工具面按 Lean 开档算，与环境无关（否则同一棵树能生成两份不同的文档）：
    Lean 关着时 L 这一格不存在（`leanscope.LEAN_ONLY_ROLES`），于是文档会少一整节
    —— 而"少一节"与"这一节写错了"在 diff 里长得一样。十一格是完整面；关档少的
    只是 L 那一格，读者看 L 那一节开头的说明即可。钉死在这里而不是靠调用方的环境
    变量：判据在 pytest 里跑、人在终端里跑，两处的 env 不一定一样（env 不同时
    生成的工具面会差几十件）。

    为什么用 `roles=tuple(agentflow.tools.ROLES)`（不带主控 M）：生产面
    （`agentflow tools` 与 `test_tool_surface_snapshot`）就是这一份口径；把 M
    也塞进注入角色会让 `_effective_roles` 把写工具发给主控（M 的工具面会多出
    不是主控该有的那几件）。
    """
    import os
    import tempfile

    os.environ.setdefault("AGENTFLOW_LEAN_ENABLED", "1")
    from agentflow.store import Store
    from agentflow.tools import ROLES as TOOL_ROLES
    from agentflow.tools import build_registry

    with tempfile.TemporaryDirectory(prefix="agentflow-system-docs-") as tmp:
        ws = pathlib.Path(tmp) / "ws"
        ws.mkdir(parents=True, exist_ok=True)
        store = Store(ws)
        store.init()
        return build_registry(store=store, workspace_root=ws,
                              roles=tuple(TOOL_ROLES), strict=True)


def _registry() -> Any:
    """工具面；任何模块被跳过就报错（"少而无声"是这条缺陷的形态本身）。"""
    build = _registry_build()
    if build.skipped:
        raise RuntimeError(
            "工具面装配有模块被跳过，文档不能按这个面生成（会安静地少几件工具）："
            f"skipped = {build.skipped}。"
            "第一次出现时它就是这样漏掉了 fs_tools 与 research_tools —— 不许静默跳过。"
        )
    return build.registry


def _tool_rows(registry: Any, role: str) -> list[tuple[str, str, str, str]]:
    rows = []
    for spec in sorted(registry.for_role(role), key=lambda s: s.name):
        params = (spec.params or {}).get("required") or ()
        rows.append((
            spec.name,
            " ".join(str(spec.summary or "").split()),
            str(spec.side_effect or ""),
            "、".join(f"`{p}`" for p in params) or "（无）",
        ))
    return rows


def _action_rows(role: str) -> list[tuple[str, str, str, str]]:
    from agentflow import capabilities as C

    rows = []
    for act in C.CAPABILITIES.get(role) or ():
        params = (act.params or {}).get("required") or ()
        rows.append((
            act.action,
            " ".join(str(act.summary or "").split()),
            str(act.side_effect or ""),
            "、".join(f"`{p}`" for p in params) or "（无）",
        ))
    return rows


def _role_section(role: str, registry: Any, spec: Any) -> list[str]:
    from agentflow import capabilities as C

    brief = spec.brief
    lines: list[str] = [f"## 角色 {role}", "", "### 角色设定", "", f"**{brief.duty}**", ""]
    if getattr(brief, "deliverable", ""):
        lines.append(f"- 交付物：{brief.deliverable}")
    if getattr(brief, "signature_error", ""):
        lines.append(f"- 一眼可辨的错：{brief.signature_error}")
    for label, values in (
        ("立场", getattr(brief, "stance", ())),
        ("政策（这一岗的规矩）", getattr(brief, "policy", ())),
        ("边界（不许越的线）", getattr(brief, "boundary", ())),
    ):
        if values:
            lines.append(f"- {label}：")
            lines += [f"  - {v}" for v in values]
    caps = [f"{k}＝{v}" for k, v in (spec.emphasis or {}).items() if k in FACULTIES]
    if caps:
        lines.append(f"- 官能轻重：{'；'.join(caps)}")
    lines += ["", "### 具体职责（动作表）", "", "| 动作 | 做什么 | 副作用 | 必填参数 |", "|---|---|---|---|"]
    rows = _action_rows(role)
    for name, summary, se, need in rows:
        lines.append(f"| `{name}` | {summary} | `{se}` | {need} |")
    if not rows:
        lines.append("| （无声明动作） | — | — | — |")
    out_edges = sorted(C.ALLOWED_EDGES.get(role) or ())
    in_edges = sorted(r for r, tgt in C.ALLOWED_EDGES.items() if role in (tgt or ()))
    lines += [
        "",
        "### 协作面",
        "",
        f"- 能召唤：{'、'.join(out_edges) if out_edges else '（谁都不叫：这一岗只做自己的那份）'}",
        f"- 谁能召唤它：{'、'.join(in_edges) if in_edges else '（没人：它是入口，或只由用户点名）'}",
        f"- 可被召唤：{'是' if spec.summonable else '否（在 NON_SUMMONABLE 里，只能由用户点名或流程直接进入）'}",
        f"- 写集（能改哪些表）：{'、'.join(sorted(spec.write_set)) or '（不写任何表）'}",
        "- 与谁怎么说话：只走秘书链（conductor.guide 逐跳转发，中间各跳不看正文；"
        "平级之间没有直连通道，回话也经秘书落到板项上）",
    ]
    if getattr(spec, "needs", ()):
        lines.append(f"- 依赖的缝：{'、'.join(spec.needs)}")
    tools = _tool_rows(registry, role)
    lines += [
        "",
        "### 工具面（这个角色实际拿到的件）",
        "",
        "| 工具 | 做什么 | 副作用 | 必填参数 |",
        "|---|---|---|---|",
    ]
    for name, summary, se, need in tools:
        lines.append(f"| `{name}` | {summary} | `{se}` | {need} |")
    if spec.read_only:
        # 只读 = 对其它智能体的产出只读，自己侧的产物与簿记照写（C / H / V 的
        # 工具面上都有 write_local）。「只读角色在结构上拿不到写工具」这句会与
        # 紧挨着的那张表自相矛盾。
        face_note = ("只读角色对其它智能体的产出只读；上表里那些 write_local 全是它自己侧的"
                     "产物与簿记")
    else:
        face_note = "写面按上表的 side_effect 读"
    lines += ["", f"共 **{len(tools)}** 件（声明在 src/agentflow/tools/；{face_note}）。", ""]
    lines += ["### 主要读写的文档与细节", "", "| 路径或落点 | 读还是写 | 细节 |", "|---|---|---|"]
    for path, rw, detail in ARTIFACTS.get(role, ()):
        lines.append(f"| {path} | {rw} | {detail} |")
    lines += ["", "---", ""]
    return lines


def render_role_guide() -> str:
    from agentflow import capabilities as C
    from agentflow import specs as SP

    registry = _registry()
    # 声明表与工具面各算一次：`builtin_specs()` 每次调用都会把十一个声明模块重新收成
    # 一张表，而十个角色节原先各调一次；合计那一行原先也为每个角色重造一遍工具行
    # （只要件数，`for_role` 的列表长度就是它）。
    specs = SP.builtin_specs()
    total_actions = sum(len(C.CAPABILITIES.get(r) or ()) for r in ROLES)
    total_tools = sum(len(registry.for_role(r)) for r in ROLES)
    lines = [
        "# 角色指南（十个角色 + 主控）",
        "",
        "> 这份文件是生成物：python tools/write_system_docs.py 由代码现算（职责与边界与官能与边与写集与动作表与"
        "工具面全部取自 specs、capabilities 与 tools.build_registry）。",
        "> 改了角色面却没重生成，tests/test_system_docs_are_generated.py 当场红。",
        "> 规格（判据）看 ROLE-SPECS.md；这份是给人读的介绍，两者不许互相替代。",
        "> 工具面按 **Lean 开档（十一格）** 现算；关档时少的只是 L 那一格（它开头写着这一个前提）。",
        "",
        "## 这套系统怎么分工",
        "",
        "十个角色分三层：主控 M（派活、看树、收工）→ 执行层 D / E / F / G / H（研究、实验、证明、写作、审稿）"
        "→ 支撑层 A / B / C / V / L（文献、登记、串链、签、形式化）。",
        "",
        "角色之间没有直连通路：想叫谁干活就走 conductor.summon（受 ALLOWED_EDGES 约束）；"
        "想给谁说句话就沿秘书链逐跳转发（中间各跳不看正文）。",
        "",
        f"角色数 **{len(ROLES)}**｜动作总数 **{total_actions}**｜工具面合计 **{total_tools}** 件"
        "（同一件工具可被多个角色拿到，故合计大于总件数）。",
        "",
    ]
    for role in ROLES:
        lines += _role_section(role, registry, specs[role])
    text = "\n".join(lines).rstrip() + "\n"
    assert_test_references_exist(ROLE_GUIDE.name, text)
    return text


def render_components() -> str:
    from agentflow import schema as S

    lines = [
        "# 协作系统的主要组件",
        "",
        "> 这份文件是生成物：python tools/write_system_docs.py。组件表是手写的（功能与实现细节没有单一真身），"
        "但每条点名的模块与符号由 tests/test_system_docs_are_generated.py 逐个核存在性。",
        "",
        "## 一次运行里，谁按什么顺序动",
        "",
        "```",
        "用户 -> cli / host（装配） -> agent_loop（角色循环）",
        "                            |- llmseam（问模型，带工具面与提示词）",
        "                            |- tools（模型挑的工具，带 calling_as 身份）",
        "                            |    |- store（事务写）加 schema（校验）",
        "                            |    |- conductor（派活 / 销号 / 指导）-> policy（判边）",
        "                            |    |- clock（等谁 / 等多久 / 程序生命周期）",
        "                            |    +- secretary（名册 / 板项 / 转发）",
        "                            +- closing（收工门八格）-> gates（H 的十五道）",
        "事后：readouts / webui / cli stats（只读）、sessions 加 errorstats（回看）",
        "```",
        "",
        f"领域表共 **{len(S.TABLES)}** 张（data 目录），磁盘格式版本 schema.SCHEMA_VERSION。",
        "",
        "## 组件逐个说",
        "",
        "| 组件 | 模块 | 功能（一句话） | 实现细节 | 主要落点 | 守着它的判据 |",
        "|---|---|---|---|---|---|",
    ]
    for name, module, what, how, where, judge in COMPONENTS:
        lines.append(f"| **{name}** | `{module}` | {what} | {how} | {where} | `{judge}` |")
    lines += [
        "",
        "## 三条贯穿全局的设计",
        "",
        "1. 三态：每个读数都有 checked 与 reason，没查成与查过了没问题 是两件事；折平是本仓反复踩过的坑。",
        "2. 单一真身：同一件事只许一处实现（capabilities 是调用矩阵的真身、verifications 的判决词真身、"
        "secretary.row_axis 是这一行是代理还是板项 的真身、store.tx 是写口的真身），"
        "其余处要么转发、要么由判据钉住逐字相同。",
        "3. 判据先行：每条约束都有一个 tests 文件钉住；改行为而没改判据就红，改判据而没写理由会在 review 里被问。"
        "这份文件自己就是这条的产物（生成加比对）。",
        "",
    ]
    text = "\n".join(lines).rstrip() + "\n"
    assert_test_references_exist(COMPONENTS_DOC.name, text)
    return text


def _write(path: pathlib.Path, text: str, *, check: bool) -> bool:
    old = path.read_text(encoding="utf-8") if path.is_file() else None
    if check:
        return old == text
    path.write_text(text, encoding="utf-8", newline="")
    return old == text


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="生成 docs/ROLE-GUIDE.md 与 docs/SYSTEM-COMPONENTS.md")
    ap.add_argument("--check", action="store_true", help="只比对不写盘（不一致 => 退出码 1）")
    args = ap.parse_args(argv)
    try:
        pairs = ((ROLE_GUIDE, render_role_guide()), (COMPONENTS_DOC, render_components()))
    except DocReferenceError as exc:
        # 先渲染完两份再写盘：任何一份点名的判据文件不存在，两份都不写（不留半新半旧）。
        print(f"  生成中止：{exc}")
        return 1
    bad = []
    for path, text in pairs:
        same = _write(path, text, check=args.check)
        state = "一致" if same else ("需重生成" if args.check else "已写入")
        print(f"  {path.relative_to(ROOT).as_posix()}：{state}（{len(text)} 字符）")
        if args.check and not same:
            bad.append(path.name)
    if bad:
        print("  不一致：" + "、".join(bad) + " => 跑 python -B tools/write_system_docs.py")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
