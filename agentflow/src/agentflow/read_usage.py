"""28 件 △ 里「读数 / 自查 / 写口」那一批的用法唯一渲染来源。

## 这一段修的是什么

横切审计（`temp/audit-cross/tools_matrix.md`）把 127 件逐件过了一遍，其中 28 件记
`△`：工具本身没坏，但有教不全（只到官能行 / 工具行，没有用法）或同功能重叠
（两件几乎一样，模型不知道该用哪一件）。本模块给这些件一份「什么时候用 · 落到哪 ·
被什么拒」的入口表，由 `agent_prompts.role_prompt_registry` 注册成一段
（`SECTION_ORDERS["READ_USAGE"]`）。

## 三条排版纪律

1. 只列这个角色面上真有、且别处没教到 policy/手册那一档的那几件。
   受众从 `registry.for_role` 现算；「别处已经教了」逐角色登记在
   :data:`TAUGHT_ELSEWHERE`（每一条都带落点段名），判据 `a` 收工时逐 (工具, 角色)
   现算教档 —— 那张表漏一个就红，所以"别处已经教了"不会变成静默漏教。
2. 读侧那几件的「落到哪 / 被什么拒」是同一句话（只读不落库；读不到不是「没有」；
   路径越界回 `param_error`），写在段首一次 —— 与 FIXCONN-7 的
   `_FS_COMMON_LANDING` 同一条理由：分开抄十几份，下次改拒绝语义就有十几份会漂。
   写口 / 执行件（`doc.compose_claim` / `formal.check_formal` …）的拒绝语义不同，
   写在它自己那一行内。
3. 同功能重叠组只留一个主入口：从的那一件写「只在 … 时」（:data:`GROUPS`），
   主入口不在这一段里时，限定句里点名它（`table.list` / `graph.stats` / `fs.stat` …）。

## 为什么每行那么短

业主给的预算：任一角色的总字数增量 ≤ 400。D / F / G / H 的面上各有 13–15 件落在
这一段里，工具名本身就要 230–260 字 ⇒ 每件的「什么时候用」只能压到 2–6 个字，共用的
「落到哪 / 被什么拒」压到段首一句。名字与短场景是这一段的下限：再删就只剩工具名，
那正是审计点名的「工具行」形态，所以宁可短句也不删名。
"""
from __future__ import annotations

from typing import Iterable, Sequence

SECTION_NAME = "READ_USAGE"

#: 段首：三段的框架一次说清（读侧共用的「落到哪 / 被什么拒」就在这里）。
#: 「越界回 param_error」不在这里重复：带路径的那两件（`verify.code_hash` /
#: `review.scan_text_integrity`）在各自行里已有路径口径，其余读件收的是号 / 表名。
HEAD = "读数/自查/写口入口（何时用；同组一主入口；每件落到哪、被什么拒看该行）："

#: 每件「什么时候用」（A/B/C/E/L/M/V 用；预算宽松）。
WHEN: dict[str, str] = {
    "analysis.edit_report": "交完报告又核出问题时改那一份",
    "analysis.register_report": "算完要留一份可回查的分析时",
    "attack.check_budget": "每轮开跑前问还能不能开",
    "doc.compose_claim": "起草一条能过审的断言时",
    "doc.list_documents": "查有哪些稿、哪份待审时",
    "doc.scan_claim": "单条断言落稿前自查时",
    "formal.check_formal": "核 B 已登记的那一条命题时",
    "graph.build": "首建、或疑图与台账不同步时",
    "graph.neighbors": "看一个概念的关系邻域时",
    "graph.relations_between": "判两概念之间有几条关系时",
    "ledger.resolve": "手上只有标签 / 关键词、要先选根时",
    "lit.overlap_check": "候选入库前查重时",
    "lit.stage_withdraw": "一条候选不该收、又不能留待裁时",
    "manuscripts.submission_reading": "确认签没签、进没进论文时",
    "program.list": "销号 / 交差前自查还有没有程序在跑",
    "research.list_gaps": "每轮开工先看这一张",
    "research.poll_waiting": "提交缺口后复查就绪没有",
    "review.list_findings": "查上一轮还 open 的发现时",
    "review.scan_document": "整稿机械审校时",
    "review.scan_text_integrity": "怀疑正文混进不可见字符时",
    "table.count": "只要数量、不要行本身时",
    "table.schema": "不知某张表有哪些字段 / 词表时",
    "verify.code_hash": "登记实验前算脚本指纹时",
    "verify.detect_verifier": "只答这台机器能不能形式化",
    "verify.evidence_for": "动笔引用一条实验结果之前",
    "verify.list_experiments": "要按序看全表时",
    "verify.list_verifications": "查一条命题审过几次时",
    "verify.read_proof": "重读当时审的那一份正文时",
}

#: D/F/G/H 的预算更紧（面上落在这一段的有 13–15 件）：同一件事压到 2–4 个字。
#: 不压的后果是这四个角色的提示词各涨 500+ 字，违反业主给的 ≤400 字预算。
TERSE_WHEN: dict[str, str] = {
    "attack.check_budget": "开攻前",
    "doc.compose_claim": "起草时",
    "doc.list_documents": "列稿时",
    "doc.scan_claim": "单条自查",
    "formal.check_formal": "核已登记条",
    "graph.build": "首建时",
    "graph.neighbors": "邻域",
    "graph.relations_between": "两概念",
    "ledger.resolve": "选根",
    "lit.overlap_check": "入库前",
    "lit.stage_withdraw": "撤候选",
    "manuscripts.submission_reading": "签没签",
    "program.list": "销号前",
    "research.list_gaps": "开工先看",
    "research.poll_waiting": "复查",
    "review.list_findings": "上轮",
    "review.scan_document": "整稿",
    "review.scan_text_integrity": "不可见字符",
    "table.count": "数行",
    "table.schema": "字段",
    "verify.code_hash": "指纹",
    "verify.detect_verifier": "能否形式化",
    "verify.evidence_for": "引用前查证据",
    "verify.list_experiments": "按序全表",
    "verify.list_verifications": "审过几次",
    "verify.read_proof": "当时那份",
}
for _k in WHEN:  # 两张表必须同键：漏一个会让那个角色读到空场景
    TERSE_WHEN.setdefault(_k, WHEN[_k])

#: 预算紧的那几个角色（理由见 :data:`TERSE_WHEN`）。
TERSE_ROLES: tuple[str, ...] = ("D", "F", "G", "H")

#: 非只读件的「落到哪 / 被什么拒」写在行内（读侧那几件见 :data:`HEAD`）。
INLINE: dict[str, str] = {
    "analysis.register_report": "唯一登记口：只登记你自己产出的那一行与它那份稿",
    "analysis.edit_report": "改你登记过的那一份（落 .rN 修订件）；不是你的 / 没给理由受控拒",
    "doc.compose_claim": "构造口（不落盘）；无引用当场被拒（参数表先拦 param_error），否定未分类等 validation_error",
    "formal.check_formal": "不通过≠没查成；statement_id 要指 B 已登记的那条",
    "lit.stage_withdraw": "落 rejected + 理由码，序号不变；只是缺 relevance 别撤",
    "lit.overlap_check": "不联网只查本地库；DOI 同即重复，题名近要 new_content",
}

#: 同功能重叠组：`(主入口, 从的那件, 从的那件的限定)`。限定句里点名主入口。
GROUPS: tuple[tuple[str, str, str], ...] = (
    ("table.list", "doc.list_documents",
     "只在要稿行汇总时（内容走 table.list(documents)）"),
    ("graph.stats", "graph.build",
     "只在首建 / 疑图不同步时（日常读数走 graph.stats）"),
    ("graph.neighbors", "graph.relations_between",
     "只在要两概念间的全集时（邻域走 graph.neighbors）"),
    ("table.search", "ledger.resolve",
     "只在只有标签 / 关键词、要先选根时（按字段筛行走 table.search）"),
    ("search.dedup_check", "lit.overlap_check",
     "只在候选入库前查重时（检索前置重查走 search.dedup_check）"),
    ("fs.stat", "verify.code_hash",
     "只在登记实验前算脚本指纹时（64 位整串 = fs.stat 的 sha256，同一把尺）"),
    ("verify.evidence_for", "verify.list_experiments",
     "只在要按序看全表时（按命题查证据走 verify.evidence_for）"),
    ("manuscripts.read", "verify.read_proof",
     "只在重读当时审的那一份时（盘上现稿走 manuscripts.read）"),
    ("review.scan_document", "doc.scan_claim",
     "只在单条断言落稿前自查时（整稿审校走 review.scan_document）"),
    ("review.scan_document", "review.scan_text_integrity",
     "只在怀疑正文混进不可见字符时（常规审校走 review.scan_document）"),
)

#: 审计 `temp/audit-cross` §横切二 点名的四组同功能重复（2026-11-28 DUPTOOLS 收口）。
#:
#: 每组 = `(主入口, 从件)`。本批四组全取 (b)：从件仍留在 `for_role` 上（不摘，
#: 因为每个角色面的件数与调用点都是既有判据的读数），但教法只许
#: 「只在 … 时用（走主入口）」这一种形态 —— 那句话写在各自工具的 `scenario`
#: （工具面三段格式的第二段，逐角色渲染），判据 `tests/test_fix_dup_tools.py`
#: 逐角色现算 `for_role` 并读渲染出来的那一行。
#:
#: 为什么不写进本模块的 `GROUPS`：这一段有 400 字预算（`test_fixteach_twentyeight_usage`
#: 的 g 条钉着），D/F/H 已经用到 396/383/393 字，加一行就把那条判据顶红；
#: 而工具面是逐角色同一条声明，不受这段预算约束。
AUDIT_GROUPS: tuple[tuple[str, str], ...] = (
    ("table.list", "table.count"),
    ("graph.stats", "graph.build"),
    ("clock.timer_start", "clock.alarm_start"),
    ("search.dedup_check", "lit.overlap_check"),
)

#: 已从模型面摘掉（`for_role` 不再给）、实现仍保留给内部调用的重叠件。
#:
#: 2026-11-28（FIXLEFT 摘件）：`review.scan_text_integrity` 登记在这里 —— 实现仍在
#: `review_tools.scan_text_integrity`（`review.scan` 的第一类按引用调它），入口只剩
#: `review.scan(kinds=["text_integrity"])` 与吃稿件行的 `review.scan_document`。
#: 本批四组重叠件仍都取 (b)（不摘、只改教法），所以登记集只有这一件；表留着是因为
#: 判据要能区分两件事：「按 (a) 摘掉并在这里登记」（合法）与
#: 「悄悄从面上掉了 / 登记了又塞回去」（必须红）。
RETIRED_FROM_MODEL_FACE: frozenset[str] = frozenset({"review.scan_text_integrity"})


#: D/F/G/H 的限定句压到只留「只在 … 时」那半句；只保留"主入口不在这一段里、
#: 且在这个角色上别处也没教到 policy"的那几个要点名（否则模型读不到主入口）。
TERSE_QUALIFIER: dict[str, str] = {
    "doc.list_documents": "只在稿行",
    "graph.build": "只在首建（走 graph.stats）",
    "graph.relations_between": "只在两概念间",
    "ledger.resolve": "只在只有标签时",
    "lit.overlap_check": "只在入库前",
    "verify.code_hash": "只在指纹（见 fs.stat）",
    "verify.list_experiments": "只在全表",
    "verify.read_proof": "只在当时那份",
    "doc.scan_claim": "只在单条稿前",
    "review.scan_text_integrity": "只在异常字符",
    "verify.detect_verifier": "只在问形式化时（归 L）",
}

#: 主入口那一行对「组里另一件」的限定（另一件不在这一段里、且是别处的手册件时
#: 才需要；今天一条都不需要 —— 组里另一件要么在本段另一行，要么在手册里教着）。
#: 留着这张空表是给"下一条重叠"用的落位，不是死代码：判据 b 读它。
OTHER_NOTE: dict[str, str] = {}

#: D/F/G/H 的写口 / 执行件拒绝语义也压短（长版见 :data:`INLINE`）。
TERSE_INLINE: dict[str, str] = {
    "doc.compose_claim": "构造口（不落盘），无引用即拒",
    "analysis.register_report": "只登记自己产出的那一行",
    "analysis.edit_report": "改你登记过的那一份",
    "formal.check_formal": "不通过≠没查成",
    "lit.stage_withdraw": "落 rejected + 理由码",
    "lit.overlap_check": "不联网只查本地库",
}

#: 这个角色的这几件「别处已经教到 policy/手册」，这一段不重抄（每一条带落点段名）。
#:
#: 判据 `a` 收工时逐 (工具, 角色) 现算教档：这里写错一个，那一格就落回
#: faculty/tool_line ⇒ 红。所以这张表不是"免检名单"，是"复算的登记"。
TAUGHT_ELSEWHERE: dict[str, dict[str, tuple[str, ...]]] = {
    "C": {
        "analysis.register_report": ("ROLE_BOUNDARY", "ROLE_POLICY"),
        "analysis.edit_report": ("ROLE_POLICY", "SKILLS_INDEX"),
    },
    "A": {},
    "B": {},
    "D": {},
    "E": {},
    "F": {},
    "G": {
        "doc.compose_claim": ("ROLE_POLICY",),
        "review.list_findings": ("SKILLS_INDEX",),
    },
    "H": {
        "review.scan_document": ("ROLE_POLICY",),
    },
}

#: 渲染顺序（按族排：同族的行挨着，读起来是一张表而不是一堆名字）。
ORDER: tuple[str, ...] = (
    "analysis.register_report", "analysis.edit_report",
    "attack.check_budget",
    "doc.compose_claim", "doc.scan_claim", "doc.list_documents",
    "formal.check_formal",
    "graph.build", "graph.neighbors", "graph.relations_between",
    "ledger.resolve",
    "lit.overlap_check", "lit.stage_withdraw",
    "manuscripts.submission_reading",
    "program.list",
    "research.list_gaps", "research.poll_waiting",
    "review.scan_document", "review.list_findings", "review.scan_text_integrity",
    "table.count", "table.schema",
    "verify.evidence_for", "verify.list_experiments", "verify.code_hash",
    "verify.detect_verifier", "verify.list_verifications", "verify.read_proof",
)

_QUALIFIER: dict[str, str] = {}
for _primary, _secondary, _qual in GROUPS:
    _QUALIFIER.setdefault(_secondary, _qual)


def qualifier_for(tool: str) -> str:
    """这件工具在重叠组里的限定句（不是从的那件 ⇒ 空串）。"""
    return _QUALIFIER.get(tool, "")


def taught_elsewhere(role: str) -> frozenset[str]:
    """这个角色上「别处已经教到 policy/手册」的那几件（这一段不重抄）。"""
    return frozenset(TAUGHT_ELSEWHERE.get(str(role), ()))


def _line(tool: str, role: str) -> str:
    terse = str(role) in TERSE_ROLES
    qual = qualifier_for(tool)
    if qual:
        text = (TERSE_QUALIFIER.get(tool, "") or qual.split("（")[0]) if terse else qual
    else:
        text = (TERSE_WHEN if terse else WHEN)[tool] + OTHER_NOTE.get(tool, "")
    inline = (TERSE_INLINE if terse else INLINE).get(tool)
    if inline:
        text = f"{text}（{inline}）"
    return f"{tool} {text}"


def lines(role: str, names: Iterable[str]) -> list[str]:
    """这个角色的这一段（面内一件都没有 ⇒ 空清单 = 这一段不存在）。"""
    skip = taught_elsewhere(role)
    have = set(names) - skip
    out: list[str] = [HEAD]
    out.extend(_line(tool, role) for tool in ORDER if tool in have)
    out.append("")  # 段末空行：与下一段分隔（`Section` 渲染时不留空段）
    if len(out) == 2:  # 只有 HEAD + 空行 ⇒ 这一段不存在
        return []
    return out[:-1]


def body(role: str, names: Iterable[str]) -> str:
    """这一段渲染出来的正文（判据与探针共用这一个口）。"""
    return "\n".join(lines(role, names))


def gap_tools(names: Iterable[str], role: str = "") -> Sequence[str]:
    """面内落在这 28 件、且这一段真讲了的（保持 :data:`ORDER` 的次序）。"""
    skip = taught_elsewhere(role) if role else frozenset()
    have = set(names) - skip
    return tuple(t for t in ORDER if t in have)

