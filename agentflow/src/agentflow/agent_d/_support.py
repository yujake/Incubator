"""D 包内部件共用的小工具（口径与包入口同一份）。

四个不可让步的设计、I1 / I2 / §3.1 / §3.2 的位置、以及"判据只有一份"的转发约定，见
`agent_d/__init__.py` 的模块 docstring —— 这里不复制一份会漂的副本。本文件只放状态机
小工具、置信度/关键词函数与工具栏装配。
"""
from __future__ import annotations

from collections.abc import Mapping
import json
import re
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence
from .. import conceptrows as CR
from .. import interactions as IX
from .. import schema as S
from ..store import Store, StoreError
from ..tools import ROLES
from ..tools import research_tools as RT
from ..tools.base import ToolError, ToolRegistry
from ..agentspec import AgentBrief, AgentSpec
__all__ = [
    "AgentD",
    "EvidenceError",
    "analyze_gaps",
    "install_d_tools",
    "load_trace_tools",
    "validate_tool_roles",
]
class EvidenceError(RuntimeError):
    """证据包不完整（例如问题行不存在）。"""
_C_AUTO: Any = object()
_UNSPECIFIED: Any = object()
CONFIDENCE_LEVELS = ("high", "medium", "low")
CONFIDENCE_LABELS = {"high": "高", "medium": "中", "low": "低"}
def _conf_label(level: str) -> str:
    return f"{CONFIDENCE_LABELS.get(str(level), str(level))}（{level}）"
_NEGATION_MARKERS = IX.NEGATION_MARKERS
_OPPOSITE_PAIRS = IX.OPPOSITE_PAIRS
C_NO_EVIDENCE = "无 C 侧证据"
C_API_MISSING_REASON = "C 未提供该方法（版本不匹配）"
_TOKEN_SPLIT_RE = re.compile(r"[\s，。、；：？！,.;:?!()（）\[\]【】\"'“”‘’/\\|<>《》\-—_+=*&^%$#@~`]+")
_STOPWORDS = frozenset(
    {
        "是否", "能否", "可以", "可能", "以及", "如果", "那么", "为什么", "什么",
        "如何", "怎样", "关系", "问题", "研究", "值得", "之间", "相关", "以及",
        "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
        "does", "how", "what", "why", "which", "can", "could", "into", "than",
    }
)
def _report_field(report: Any, name: str, default: Any = None) -> Any:
    """同时接受"对象"和"dict"两种报告形态。

    为什么需要这一层：设计契约（DESIGN-TOOLS.md §3.5 / §2.2）说
    ``agent_c`` 返回的是 ``AnalysisReport`` 对象，但真的把它落库之后，
    D 从盘上读回来的是 dict（``store.rows("analysis_reports")``）。
    同一个 D 必须能处理两者，否则"从报告行续跑"这条可中断/可续跑的路径就走不通。
    """
    if report is None:
        return default
    if isinstance(report, Mapping):
        return report.get(name, default)
    return getattr(report, name, default)
def _as_mapping(value: Any) -> dict:
    """把"期望是对象"的自由形状值收成 dict（脏值 ⇒ `{}`，不抛）。

    2026-10-17（agents #1/#2）：`dict(...)` 对 str/list-of-1 会抛 `ValueError`、
    对 int 抛 `TypeError`；这些值来自别的角色的报告载荷，声明面管不到内层。
    """
    if isinstance(value, Mapping):
        return dict(value)
    return {}


def _as_list(value: Any) -> list:
    """把"期望是数组"的自由形状值收成 list（脏值 ⇒ `[]`，不抛）。agents #3。"""
    if isinstance(value, (list, tuple)):
        return list(value)
    return []


def _as_report_dict(report: Any) -> dict:
    """把报告对象/字典规整成 dict（只取 D 用得到的字段）。"""
    return {
        "report_id": _report_field(report, "report_id"),
        "kind": _report_field(report, "kind", ""),
        "request": _report_field(report, "request", "") or "",
        # 2026-10-17（子代理 agents #1）：`report` 的声明只有 `{"type":"object"}`，
        # 所以内层可能是 list/str/int —— `dict("abc")` / `dict(["a"])` 都会抛。
        # 脏值按"没有这一格"处理：「不崩，也不假装读到了」。
        "params": _as_mapping(_report_field(report, "params", {})),
        "summary": _report_field(report, "summary", "") or "",
        "payload": _as_mapping(_report_field(report, "payload", {})),
        "warnings": _as_list(_report_field(report, "warnings", [])),
        "truncated": bool(_report_field(report, "truncated", False)),
        "markdown_path": _report_field(report, "markdown_path"),
    }
def _digest(text: Any, width: int = 200) -> str:
    """单行化 + 截断。报告里引用原文时用，保证 markdown 表格不被打散。"""
    s = " ".join(str(text or "").split())
    return s if len(s) <= width else s[: width - 1] + "…"


def suggestions_reading(info: Mapping[str, Any]) -> dict[str, Any]:
    """C 报告 `payload.suggestions` 的只读摘要（不是候选，不建研究问题）。

    2026-12-16（决策 2）：C 的 `suggestions`（`detour` / `too_hard` + `proposed_statement`
    / `replaces` / `readings` / `why`）是「台账上还没有的提议」，不是 `_candidates_from`
    认的结构化候选（没有 concept/relation 代号，硬塞会撞 `_content_key`）。所以
    `D.ingest` 仍不自动建题，只把这份读数放进 `last_ingest`（`ingest_detailed` 带出），
    让 D 读过之后自行 `D.propose_question` / 把方向交给 F（见 D 的 policy/手册）。

    三态：`suggestions_checked=False` 是 payload 读不成（不是列表 / 有非对象项）；
    `suggestions=[]` 且 checked 才是「查过、没有建议」。`readings` 不进摘要（各报告形状
    不同：串 / 列表 / 对象），要原文回 `analysis_reports` 那行读。
    """
    payload = info.get("payload") if isinstance(info.get("payload"), Mapping) else {}
    raw = payload.get("suggestions")
    out: dict[str, Any] = {"suggestions": [], "suggestions_checked": True,
                           "suggestions_note": ""}
    if raw is None:
        return out
    if not isinstance(raw, list):
        out["suggestions_checked"] = False
        out["suggestions_note"] = "payload.suggestions 不是列表 ⇒ 没读成（不是没有建议）"
        return out
    notes: list[str] = []
    for one in raw:
        if not isinstance(one, Mapping):
            out["suggestions_checked"] = False
            notes.append("有一条 suggestion 不是对象 ⇒ 那一条没读成")
            continue
        out["suggestions"].append({
            "kind": _digest(one.get("kind"), 40),
            "proposed_statement": _digest(one.get("proposed_statement"), 240),
            "replaces": _digest(one.get("replaces"), 160),
            "why": _digest(one.get("why"), 160),
        })
    out["suggestions_note"] = "；".join(dict.fromkeys(notes))
    return out
def question_keywords(question: str, extra: Iterable[str] = ()) -> list[str]:
    """从问题文本里抽出用于核实命中数的关键词。

    规则：按标点/空白切分 → 去停用词与单字 → 对较长的中文片段补 2-gram。
    这是"可核实判据"的基础：判据 (a) 说的"关键词命中数为 0"，命中的对象
    就是这里产出的词。
    """
    words: list[str] = []
    seen: set[str] = set()
    for raw in _TOKEN_SPLIT_RE.split(str(question or "")):
        token = raw.strip()
        if len(token) < 2 or token.lower() in _STOPWORDS:
            continue
        if token not in seen:
            seen.add(token)
            words.append(token)
    for extra_text in extra:
        token = str(extra_text or "").strip()
        if len(token) >= 2 and token not in seen:
            seen.add(token)
            words.append(token)
    # 中文长片段补 2-gram：整段"阿贝尔群与域之间的交换性条件"几乎不可能
    # 逐字出现在某条 quote 里，2-gram 才是有实际召回力的单位。
    grams: list[str] = []
    for token in words:
        if len(token) >= 5 and not re.fullmatch(r"[\x00-\x7f]+", token):
            grams.extend(token[i : i + 2] for i in range(len(token) - 1))
    for g in grams:
        if g not in seen:
            seen.add(g)
            words.append(g)
    return words[:40]
def keyword_hits(keywords: Sequence[str], relations: Sequence[Mapping[str, Any]]) -> dict:
    """关键词在关系 ``quote``/``description`` 里的命中统计（判据 a 的中间值）。

    返回值刻意把每个关键词的命中数与命中样例都打出来：
    §3.4 要求"评分函数必须能逐项打印中间值，否则 D 无法判断该不该信"，
    这条判据同理 —— D 的结论必须能被逐项复核。
    """
    per: dict[str, int] = {}
    samples: dict[str, str] = {}
    blobs = [
        (rel.get("relation_id"),
         f"{rel.get('quote') or ''}\n{rel.get('description') or ''}")
        for rel in relations
    ]
    for kw in keywords:
        n = 0
        sample = ""
        for rid, blob in blobs:
            if kw and kw in blob:
                n += 1
                if not sample:
                    sample = f"{rid}:{_digest(blob, 80)}"
        per[kw] = n
        if sample:
            samples[kw] = sample
    total = sum(per.values())
    hit_kws = [k for k, v in per.items() if v > 0]
    return {
        "per_keyword": per,
        "samples": samples,
        "total": total,
        "hit_keywords": hit_kws,
        "distinct_hit_keywords": len(hit_kws),
        "keyword_count": len(keywords),
    }
def _contains(haystack: str, needle: str) -> bool:
    """按词边界包含判断。转发到 :func:`interactions.contains`（唯一权威实现）。"""
    return IX.contains(haystack, needle)
def _negated(text: str) -> bool:
    """文本里是否出现否定标记。转发到 :func:`interactions.negated`。"""
    return IX.negated(text)
def _opposite_flags(text: str) -> set[tuple[str, str]]:
    """文本命中的"对立词组"。转发到 :func:`interactions.opposite_flags`。"""
    return IX.opposite_flags(text)
def detect_contradictions(relations: Sequence[Mapping[str, Any]]) -> list[dict]:
    """找出互相矛盾的两条关系（§4.4 判据 3）。

    转发到 :func:`interactions.detect_contradictions`（唯一权威实现）：
    判据（同一概念组 + 否定/对立标记不一致）与返回结构都由那里定义，
    本函数不再持有任何自己的判定逻辑。
    """
    return IX.detect_contradictions(relations)
def analyze_gaps(
    relations: Sequence[Mapping[str, Any]],
    *,
    keywords: Sequence[str],
    degree: int,
    degree_threshold: int = 2,
    concept_count: int = 0,
) -> dict:
    """按 §4.4 的三条可核实判据评估"知识是否不足"。

    ## 为什么形参只剩 `relations`（2026-11-20，WIREUP 路）
    改前第一个位置参数是 `relation_ids: Sequence[str]`，函数体一次都没读它，
    两个调用点却都为它现造一份列表（`agent_d/assess.py` 的 `[c["relation_id"] …]`
    与 `tests/test_agent_d.py` 的字面量）。关系号本身就在 `relations` 每一行的
    `relation_id` 里，判据（关键词命中 / 度数 / 核验数 / 矛盾对）一个都不用"另一份号表" ——
    所以删掉它：少一处"传了等于没传"的假接口，也不再有第二份号表可能和行不一致。
    判据：`tests/test_wireup_residue.py`（正控：旧签名接受第一个位置参数 ⇒ 红）。

    返回 ``{"insufficient": bool, "criteria": [...], "priority": str, "confidence": str}``以及
    全部中间值（命中数、度数、已验证条数、矛盾对数），使结论可以被逐项复核。
    判据与优先级：
    | 判据 | 条件 | 优先级 | 理由 ||---|---|---|---|| a 关键词零命中 | 命中关键词数 == 0 | high | 库里完全没谈过这件事，不是
    "谈得少" || b 度数低且无核验 | degree < 阈值 且 无 ``quote_verified=True`` | medium | 谈过，但既冷门又没原文支撑
    || c 内在矛盾 | 存在矛盾关系对 | high | 文献之间真实分歧，最值得研究 |
    ``insufficient`` 只要任一条成立。没有"感觉不够"这一条，也没有"关系太少就说不够"这种看上去合理、实则无法反驳的软判据。
    """
    verified_count = sum(1 for r in relations if r.get("quote_verified") is True)
    hits = keyword_hits(keywords, relations)
    contradictions = detect_contradictions(relations)

    criteria: list[dict] = []
    if hits["distinct_hit_keywords"] == 0 and keywords:
        criteria.append(
            {
                "id": "a_no_keyword_hit",
                "ok": True,
                "priority": "high",
                "detail": (
                    f"关键词 {hits['keyword_count']} 个，在 {len(relations)} 条相关关系的 quote/description 中"
                    f"命中数为 0（逐词命中：{hits['per_keyword']}）"
                ),
            }
        )
    if degree < degree_threshold and not verified_count:
        criteria.append(
            {
                "id": "b_low_degree_unverified",
                "ok": True,
                "priority": "medium",
                "detail": (
                    f"相关概念度数 {degree} < 阈值 {degree_threshold}，且 {len(relations)} 条关系里"
                    "没有一条 quote_verified=True（连一条有原文支撑的关系都没有）"
                ),
            }
        )
    if contradictions:
        criteria.append(
            {
                "id": "c_contradiction",
                "ok": True,
                "priority": "high",
                "detail": (
                    f"发现 {len(contradictions)} 对互相矛盾的表述："
                    + "；".join(
                        f"{c['relation_ids'][0]} vs {c['relation_ids'][1]}（{'，'.join(c['signals'])}）"
                        for c in contradictions[:3]
                    )
                ),
            }
        )

    if any(c["priority"] == "high" for c in criteria):
        priority = "high"
    elif criteria:
        priority = "medium"
    else:
        priority = "low"

    return {
        "insufficient": bool(criteria),
        "criteria": criteria,
        "priority": priority,
        "confidence": evidence_confidence(
            relations, degree=degree, concept_count=concept_count, contradictions=len(contradictions)
        ),
        "hits": hits,
        "contradictions": contradictions,
        "verified_count": verified_count,
        "degree": degree,
        "degree_threshold": degree_threshold,
    }
def evidence_confidence(
    relations: Sequence[Mapping[str, Any]],
    *,
    degree: int = 0,
    concept_count: int = 0,
    contradictions: int = 0,
) -> str:
    """由可核实的证据量算出置信度上限（§4.5）。

    评分刻意保守：
      + 每条 ``quote_verified=True`` 的关系 +1（有原文支撑是唯一强信号）
      + 度数 >= 3 再加 1（不是孤例）
      + 两个以上概念相关再加 0.5
      - 每条 ``quote_verified=False`` 的关系 -1（引文找不到 = 可疑）
      - 存在矛盾 -0.5（分歧未解决，结论只能是低）
    阈值：>=3 high；>=1.5 medium；否则 low。

    这个函数是上限：``_llm_refine`` 只允许把它调低。
    """
    if not relations:
        return "low"
    score = 0.0
    for r in relations:
        verified = r.get("quote_verified")
        if verified is True:
            score += 1.0
        elif verified is False:
            score -= 1.0
    if degree >= 3:
        score += 1.0
    if concept_count >= 2:
        score += 0.5
    if contradictions:
        score -= 0.5
    if score >= 3.0:
        return "high"
    if score >= 1.5:
        return "medium"
    return "low"
def _rank(level: str) -> int:
    return {"low": 0, "medium": 1, "high": 2}.get(level, 0)
def _rank_min(a: str, b: str) -> str:
    """取较低的一档。用于"LLM 不许拔高置信度"这条硬规则。"""
    return a if _rank(a) <= _rank(b) else b
def _fallback_trace_tools(store: Any) -> list[Any]:
    """内置的最小替身：只在 ``tools.trace_tools`` 缺失/注册失败时才被注册。
    
    这不是"重新实现别人的模块"，而是降级路径：- 外部 ``trace_tools`` 缺失或注册失败时，本函数产出的工具才会被注册（判断在 :func:
    `install_d_tools`：注册表里一个 ``trace.*`` 都没有 ⇒ 走降级）；- 外部存在且注册成功时，D 走的是真正的溯源工具，本函数的产物一个都不注册；
    - 降级时，D 至少要能把"关系 → 引文/陈述 → 文献"这条 L1/L2 链路走完，否则整个 D 循环都无法自检。它返回的数据形状与
    DESIGN-TOOLS.md §4.3 描述的 L1/L2 一致（关系行 + 概念行 + 文献行），不做任何额外推断。
    
    两条形态上的硬要求（都踩过坑）： 1. ``roles`` 必须是 ``("C", "D")`` —— 与 ``schema.ROLES`` 逐字一致。这三个 spec 原
    先写的是 ``("agent-C", "agent-D")``，而 ``install_d_tools``绕过 ``build_registry`` 的角色断言，于是它们装
    上了却永远过滤不出来。 2. 读表失败必须转成 ``ToolError``（见内部 ``_table``）：否则 ``StoreError``会逃逸成 
    ``kind="unexpected"``，"表读不出来"与"表里没有这一行"就分不清了。
    """
    from ..tools.base import spec_from_dataclass_fields, tool

    def _table(name: str) -> list[dict]:
        """读表；失败时抛 ``ToolError`` 而不是把原异常漏出去。

        为什么必须转换：``ToolRegistry.call`` 只把 ``ToolError`` 映射成有类型的
        ``kind="tool_error"``，其余异常一律兜成 ``kind="unexpected"``
        （映射点就是 ``tools.base.ToolRegistry.call`` 里那两支 ``except``）—— 那是"类型信息丢失"的失败，
        报告审计一节只能显示 ``StoreError: ...`` 而说不出这是表读不出来。
        转换之后，"表坏了"与"表里确实没有这一行"在 ``last_tool_errors`` 里
        是两种可区分的记录（三态：读到 / 没读到 / 读不了）。
        """
        try:
            return store.rows(name)
        except StoreError as e:
            raise ToolError(f"读表 {name} 失败：{e}") from e

    @tool(
        "trace.relation",
        "【内置降级替身】按 relation_id 取该关系的逐字表述（quote/description/page_range/status）。",
        spec_from_dataclass_fields("trace.relation", {"relation_id": "string"}, required=("relation_id",)),
        side_effect="read",
        # 角色名必须与 `schema.ROLES` 逐字一致（这里是 "C"/"D"，不是
        # "agent-C"/"agent-D"）。原先写的是带前缀的形态，而 `install_d_tools`
        # 绕过了 `build_registry` 的角色断言 ⇒ `for_role("C")/("D")` 永远拿不到
        # 这三个替身工具（静默少工具）。现在装配期会断言（见 `validate_tool_roles`）。
        roles=("C", "D"),
        tags=("trace", "fallback"),
    )
    def trace_relation(relation_id: str):
        row = next((r for r in _table("relations") if r.get("relation_id") == relation_id), None)
        if row is None:
            return {"found": False, "relation_id": relation_id, "source": "fallback"}
        return {
            "found": True,
            "source": "fallback",
            "relation_id": relation_id,
            "concept_ids": list(row.get("concept_ids") or []),
            "lit_id": row.get("lit_id"),
            "quote": row.get("quote") or "",
            "description": row.get("description") or "",
            "statement": row.get("statement") or "",
            "page_range": row.get("page_range") or {},
            "status": row.get("status"),
            "quote_verified": row.get("quote_verified"),
        }

    @tool(
        "trace.concept",
        "【内置降级替身】按 concept_id 取概念定义 + 它参与的全部关系的表述。",
        spec_from_dataclass_fields("trace.concept", {"concept_id": "string"}, required=("concept_id",)),
        side_effect="read",
        roles=("C", "D"),
        tags=("trace", "fallback"),
    )
    def trace_concept(concept_id: str):
        # 概念行走过渡层（老字段名投影）：并表之后它们住 `statements` 的
        # `kind="concept"` 那一档，`store.rows("concepts")` 已经是受控错。
        # 走 `conceptrows` 之后落刀前后这一格的行为不变（这是"统一入口"的用处）。
        concept_rows = CR.view(store, shape="legacy")["rows"]
        row = next((c for c in concept_rows if c.get("concept_id") == concept_id), None)
        rels = [
            {
                "relation_id": r.get("relation_id"),
                "concept_ids": list(r.get("concept_ids") or []),
                "quote": r.get("quote") or "",
                "description": r.get("description") or "",
                "status": r.get("status"),
                "quote_verified": r.get("quote_verified"),
                "lit_id": r.get("lit_id"),
            }
            for r in _table("relations")
            if concept_id in (r.get("concept_ids") or [])
        ]
        if row is None and not rels:
            return {"found": False, "concept_id": concept_id, "source": "fallback"}
        return {
            "found": True,
            "source": "fallback",
            "concept_id": concept_id,
            "name": (row or {}).get("name") or "",
            "definition": (row or {}).get("definition") or "",
            "related_concepts": list((row or {}).get("related_concepts") or []),
            "aliases": list((row or {}).get("aliases") or []),
            "relations": rels,
            "degree": len(rels),
        }

    @tool(
        "trace.literature",
        "【内置降级替身】按 lit_id 取文献元数据与本地文件存在的**事实**（不读正文，正文由 K 的 L3 工具负责）。",
        spec_from_dataclass_fields("trace.literature", {"lit_id": "string"}, required=("lit_id",)),
        side_effect="read",
        roles=("C", "D"),
        tags=("trace", "fallback"),
    )
    def trace_literature(lit_id: str):
        row = next((r for r in _table("literature") if r.get("lit_id") == lit_id), None)
        if row is None:
            return {"found": False, "lit_id": lit_id, "source": "fallback"}
        path = None
        try:
            path = store.library_path(row.get("path"))
        except StoreError:
            path = None
        return {
            "found": True,
            "source": "fallback",
            "lit_id": lit_id,
            "title": row.get("title") or "",
            "type": row.get("type"),
            "year": row.get("year"),
            "doi": row.get("doi"),
            "processed": bool(row.get("processed")),
            "download_status": (row.get("download") or {}).get("status"),
            "file_exists": bool(path and path.exists()),
            # 刻意不返回正文：内置替身不做正文抽取（那是 L3 的贵操作），
            # 宁可在报告里写"未下钻正文"，也不假装读过。
            "text_available": False,
        }

    return [trace_relation, trace_concept, trace_literature]
def load_trace_tools() -> Any | None:
    """惰性导入 ``tools.trace_tools``。

    为什么惰性：该模块由别人同时编写，D 必须能在它还不存在时被导入、
    doctest、自检、跑端到端。用一个模块级 try/except 换来的代价只是
    "用到时才知道缺" —— 而那时我们有明确的降级路径。
    """
    try:
        from ..tools import trace_tools as _tt  # type: ignore[import-not-found]
    except Exception:
        return None
    return _tt
def validate_tool_roles(reg: ToolRegistry) -> None:
    """装配期断言：注册表里每个 spec 声明的角色都必须在 :data:`ROLES` 里。
    ## 为什么要把这段校验复制到 D 的装配路径上（而不是"再写一份判据"）
    判据本身只有一份，就是 :data:`ROLES`（定义在 ``schema.ROLES``，``tools/__init__.py`` 里那句 ``from ..schema import ROLES`` 只是把它引过来）。
    ``tools/__init__.py`` 的 ``build_registry`` 已经做过这件事，但 :func:`install_d_tools` 不走 ``build_registry``（它自己
    ``ToolRegistry(name="agent-D")`` + ``register_function``），于是那段断言在这里完全缺席。后果是实测过的：``_fallback_trace_tools`` 的三个 spec 写
    成 ``roles=("agent-C", "agent-D")``，角色名非法却一路注册成功，``for_role("C")/("D")`` 永远拿不到它们 —— 静默少工具，正是 ``build_registry`` 里那段历史
    bug 注释（``tools/__init__.py``，后来由 ``tools.base.ToolRegistry._reject_unknown_roles`` 把判据前移到注册期）记的同型复发。
    这里刻意只写符号名、不写行号：行号在本仓库的并行开发下几十分钟就会漂，而符号名可被断言存在（``.noai-paths`` 的维护纪律：理由里用反引号写符号名、刻意不写 ``文件:行号``）。
    为什么不能"什么都不做、只改对角色名"：那样只是修好了这一次的拼写。判据必须在每个装配入口都执行，否则下一个改这里的会重犯。为什么不能改 ``tools/__init__.py`` 把这段抽成公开函数：该文件不在本次可改范围内（见报
    告"要改但不能改"一节）。因此这里直接复用``ROLES`` 这一唯一判据 + ``ToolError`` 这一唯一异常类型，错误文案与 ``build_registry`` 保持一致（同一个判据、同一句话）。
    Raises------ToolError 存在角色名不在 ``ROLES`` 里的工具；错误里逐条列出"工具名 → 非法角色"。
    """
    bad_roles: dict[str, list[str]] = {}
    for spec in reg._specs.values():
        unknown = [r for r in spec.roles if r not in ROLES]
        if unknown:
            bad_roles[spec.name] = unknown
    if bad_roles:
        raise ToolError(
            f"以下工具声明了不在 ROLES{ROLES} 里的角色：{bad_roles}。"
            "角色名是跨模块约定，拼法不一致会让 for_role() 静默漏掉这些工具。"
        )
def install_d_tools(
    store: Store,
    *,
    registry: ToolRegistry | None = None,
    trace_tools: Any | None = None,
) -> ToolRegistry:
    """装配 D 的工具栏：研究工具 + 溯源工具（外部优先，缺失时用内置替身）。
    
    返回装配好的 ``ToolRegistry``。D 只通过 ``registry.call(...)`` 使用这些工具（而不是直接 import 函数），因此：- 外部工具
    还没写好时，D 不会 ImportError；- 未来把工具换成 LLM 可调用的形态时，D 一行都不用改。
    
    装配完成后必经 :func:`validate_tool_roles`：角色名拼错必须在装配期炸，不能变成"装是装上了，按角色过滤时静默少几个"。注意这条校验也覆盖
    ``registry=`` 注入的注册表（那正是外部 ``trace_tools`` 的入口）。
    
    Raises------ToolError 任一已注册工具声明了非法角色名（见 :func:`validate_tool_roles`）。
    """
    reg = registry if registry is not None else ToolRegistry(name="agent-D")
    RT.install(reg, store)
    # 猜想台账不再装在 D 的工具面上（业主 2026-11-13 裁定甲）：那一行只能由产出侧
    # （E 的实验 / F 的稿命题 / B 的收录）经 `agentflow.conjectureledger.register` 落账，
    # 通用写口也被 `store.direct_write_refusal("conjectures")` 挡住 ⇒ D 这边连工具都不该有。
    tt = trace_tools if trace_tools is not None else load_trace_tools()
    last: Exception | None = None
    if tt is not None:
        # 外部 `trace_tools.register` 目前是 `register(registry, *, store=None, graph=None)`
        # —— store 是仅关键字参数。所以必须按关键字传：位置传会 TypeError。
        # 两种形态都试一遍是为了兼容对方后续可能的签名调整（register(registry, store)）。
        for call in (lambda f: f(reg, store=store), lambda f: f(reg, store)):
            fn = getattr(tt, "register", None)
            if not callable(fn):
                last = TypeError(f"{type(tt).__name__} 没有可调用的 register()")
                break
            try:
                call(fn)
                break
            except TypeError as e:
                last = e
                # 只吞"签名不匹配"这一种 TypeError：如果 register 已经把工具注册进去了
                # 才报别的 TypeError，重试另一种形态会撞上"工具名重复"，所以先看结果。
                if any(n.startswith("trace.") for n in reg.names()):
                    break
                continue
            except Exception as e:  # 对方模块自身的 bug：不阻断 D，走降级
                last = e
                break
    if not any(n.startswith("trace.") for n in reg.names()):
        # 外部缺失 / 形态不匹配 => 注册内置降级替身，保证 D 至少能走 L1/L2
        for fn in _fallback_trace_tools(store):
            name = getattr(getattr(fn, "__tool_spec__", None), "name", "")
            if name and name not in reg:
                reg.register_function(fn)
        # 降级是可观测的：原因记在 registry 上，报告与自检都会打印它，
        # 而不是悄悄少用一部分能力（"没做"和"做了但没结果"必须能区分）。
        setattr(reg, "trace_fallback_reason", f"{type(last).__name__}: {last}" if last else "trace_tools 不可用")
    # 放在最后：降级替身也要过校验（它们曾经正是出错的那一批）。
    validate_tool_roles(reg)
    # ---- 绑定角色（`P-14`）：这张注册表代表 D，`AgentD._call` 的每次调用都会被
    # 判一次"D 拿不拿得到这个工具"（`research.*` 是 D 的，`graph.*` / `trace.*` 是 C/D 共用的）。
    # 不绑的话那些调用会全部以"调用方没有声明角色"失败 —— 只读约束的刀不许靠"没写"来拿，
    # 但也不能因为"没写"把 D 自己的手一起砍掉。
    if reg.bound_role is None:
        reg.bound_role = "D"
    return reg
from ..specs.d import SPEC  # noqa: E402,F401



# ---------------------------------------------------------------- S-07 的读数

#: `report_landing_reading` 的口径（2026-10-02 主控现场更正）：数的是
#: `store.rows("tasks")` 的落盘行，不是全量召唤流水；权威读数是 `sessions/*.jsonl`
#: 的 `events` 重放。凡"数召唤行数"的读数都必须自带口径，跨口径比大小是错的用法。
_REPORT_LANDING_CALIBER = (
    "按 store.rows(\"tasks\") 数（tasks 台账的落盘行，可能只是缓存/最近一次落盘）；"
    "权威读数是 sessions/*.jsonl 的 events 重放 —— 两个口径的数不许互相比"
)


def report_landing_reading(store) -> dict:
    """S-07 的读数：D 的 `write_report` 落了盘、台账里有没有一行（只读）。

    ## 2026-11-22 之后（`A-0c-2` CONTRACT-DRESEARCH）：落点有了

    改前这一格是"结构性为 0"：`schema.REPORT_KINDS` 里全是 C 的分析器档位，
    `WRITE_SETS["D"]` 里也没有 `analysis_reports` ⇒ 给 D 的报告"找个落点"要改硬契约
    （`44 J-01` 的裁定是"只加读数、不改契约"）。真机读数（`44 S-07`）因此是
    45 次 `write_report` 只落磁盘、表 0 行，而下游把"有产物无台账"读成"D 没产报告"。

    业主授权"改硬契约先斩后奏"之后，落点落在 `documents`：`kind=research` 的那一行
    （写侧 `agent_d.write_report` → `doc_tools.record_research_report`；
    词表真身 `schema.DOC_KINDS` / `schema.RESEARCH_DOC_KIND`）。于是这一格从
    "结构性为 0"变成真的去数：

    * `landing_tables`：能给 D 的报告当落点的表 —— 由"`RESEARCH_DOC_KIND` 在 `DOC_KINDS` 里"
      现算（不是写死 `["documents"]`：把词表那一档摘掉，这一格必须当场变回 `[]`）；
    * `landed`：`documents` 里 `kind=research` 的行覆盖的不同路径数（一份报告 = 一个
      路径）；`landed_rows` 是行数（同一路径重写推进 `revision`，不是多一份报告）；
    * `kind_writable`：词表那一档在不在（`False` ⇒ 结构上仍然落不进表）；
    * 三态：`tasks` / `documents` / 词表读不出来 ⇒ `checked=False` + `reason`
      （"没查成"既不折成"没有落点"，也不折成"落得很干净"）。

    ## 口径（2026-10-02 主控现场更正）

    `calls` 数的是 `store.rows("tasks")`（台账的落盘行），不是全量召唤流水；权威读数是
    `sessions/*.jsonl` 里的 `events` 重放。返回里的 `caliber` 逐字写这件事 ——
    跨口径比大小是错的用法（`landed > calls` 完全可能：一次调用写多份 / tasks 行被裁掉）。
    """
    def _fail(reason: str, *, calls: int = 0, tables: list | None = None,
              writable: bool = False) -> dict:
        return {"checked": False, "reason": reason, "calls": calls, "landed": 0,
                "landed_rows": 0, "landing_tables": tables or [],
                "kind_writable": writable, "caliber": _REPORT_LANDING_CALIBER}

    try:
        rows = list(store.rows("tasks"))
    except Exception as exc:  # noqa: BLE001 - 读不出来如实报，不折成"没有调用"
        return _fail(f"tasks 读不出来：{type(exc).__name__}: {exc}")
    calls = [r for r in rows
             if str(r.get("role") or "") == "D"
             and str(r.get("action") or "") == "write_report"
             and str(r.get("status") or "") in ("done", "failed", "cancelled")]
    try:
        from .. import schema as _S

        kind = str(getattr(_S, "RESEARCH_DOC_KIND", "research"))
        kinds = tuple(getattr(_S, "DOC_KINDS", ()) or ())
    except Exception as exc:  # noqa: BLE001 - 词表读不到就不声称"能落 / 不能落"
        return _fail(f"`schema` 的 kind 词表读不出来（{type(exc).__name__}: {exc}）"
                     "⇒ 这一格没查成", calls=len(calls))
    writable = kind in kinds
    tables = ["documents"] if writable else []
    try:
        docs = [dict(r) for r in store.rows("documents")]
    except Exception as exc:  # noqa: BLE001 - 同上：读不出来是"没查成"
        return _fail(f"documents 读不出来：{type(exc).__name__}: {exc}",
                     calls=len(calls), tables=tables, writable=writable)
    mine = [r for r in docs if str(r.get("kind") or "") == kind]
    paths = sorted({str(r.get("markdown_path") or "").strip().replace("\\", "/")
                    for r in mine if str(r.get("markdown_path") or "").strip()})
    note = (
        f"D 的 `write_report` 现在有落点：`documents` 里 `kind={kind}` 的那一行"
        f"（写侧 `agent_d.write_report` → `doc_tools.record_research_report`，"
        f"行与那份 markdown 同一笔事务）。这一格数的是台账里的行，不是盘上的文件 ——"
        f"`report_files` 数文件、这一格数行，两者对不上本身就是一条读数。"
        if writable else
        f"`schema.DOC_KINDS` 里没有 {kind!r} ⇒ D 的报告在台账里**没有落点**"
        "（结构性，不是「这次没写」）：盘上的 markdown 仍在，但下游按台账读不到它。")
    return {
        "checked": True,
        "reason": "",
        "caliber": _REPORT_LANDING_CALIBER,
        "calls": len(calls),
        "landed": len(paths),
        "landed_rows": len(mine),
        "landing_tables": tables,
        "kind_writable": writable,
        "paths": paths[:8],
        "task_ids": [str(r.get("task_id") or "") for r in calls[:10]],
        "note": note,
    }


#: S-09（非 LLM 半）用的两组词：说满了与留了余地的措辞。
#: 它们是"文本与数字一致化"这条判据的字面面；刻意不追求覆盖全部汉语措辞
#: （那样的表永远列不全），只钉住最容易出现的两类夸大/两类保守。
_OVERCLAIM_MARKERS = ("证明了", "证毕", "必然", "确定成立", "定理", "已成定理", "毫无疑问")
_HEDGE_MARKERS = ("也许", "可能", "推测", "不确定", "尚不清楚", "有待", "疑似", "大概")

#: 置信度档名 → 这一条判据的两个门槛（0.5 / 0.8）上的数字替身。
#:
#: 为什么需要这道桥：`research` 那一格的 `confidence` 是受控档名
#: （`CONFIDENCE_LEVELS`：high / medium / low），而这个判据的两条阈值是数字
#: （< 0.5 判夸大、>= 0.8 判保守）。改前它只做 `float(confidence)` ⇒ 收到 D 自己产出的
#: 那一档永远落 `checked=False`（"不是数字"）—— 判据在真实调用面上一次都查不成，
#: 只有测试直接喂浮点数时才绿。桥只服务这一条判据：low 落 0.5 以下、high 落 0.8 以上、
#: medium 落在两条门槛之间（两个方向都不判），于是"低档说满了 / 高档留余地"各有一档
#: 能命中，而"中档"不被任何一端误伤。
_CONFIDENCE_NUMBERS: dict[str, float] = {"low": 0.3, "medium": 0.6, "high": 0.9}


def conclusion_consistency_reading(*, conclusion: str, confidence: float | str | None) -> dict:
    """S-09 的判据（非 LLM 半）：`conclusion` 的措辞与 `confidence` 数字一致吗？
    ## 为什么这是一条判据而不是"让 LLM 自己注意"（`44 S-09`）
    真机缺陷形态：`_llm_refine` 只夹数字、文本原样采用 ⇒ 数字 0.3 而措辞写"证明了"。那是报告层面的夸大：读报告的人（与下游的引用者）看的是措辞，不是那个
    小数。 LLM 接线那一半属残余集 R1（E5 给 D 接 LLM），这一半不需要模型：
    | 输出 | 什么时候 ||---|---|| `"overstated"` | 数字 < 0.5 而措辞里有"说满了"的词（`_OVERCLAIM_MARKERS`）
    || `"understated"` | 数字 >= 0.8 而措辞里有"留余地"的词（`_HEDGE_MARKERS`） || `"consistent"` | 其余（含
    "数字高、措辞也硬"与"数字低、措辞也软"） || `checked=False` | `confidence is None`（没给数字 ⇒ 这一格没查成，不是"一致"）
    |
    三态纪律：`confidence=None` 不许折成 `"consistent"` —— 那会把"没有数字可比"读成"比过了、一致"。
    置信度的两种写法都收：浮点数字，或 D 真正产出的档名（`CONFIDENCE_LEVELS`；经
    `_CONFIDENCE_NUMBERS` 折成门槛上的数字）。只有别的字符串才落 `checked=False`。
    """
    text = str(conclusion or "")
    if confidence is None:
        return {"checked": False, "verdict": "", "reason": "没有 confidence 数字 ⇒ 这一格没查成"
                                                        "（不是「一致」）"}
    try:
        conf = float(confidence)
    except (TypeError, ValueError):
        conf = _CONFIDENCE_NUMBERS.get(str(confidence).strip())
        if conf is None:
            return {"checked": False, "verdict": "",
                    "reason": f"confidence 既不是数字也不是受控档名"
                              f"（{confidence!r}）⇒ 这一格没查成"}
    over = [w for w in _OVERCLAIM_MARKERS if w in text]
    hedge = [w for w in _HEDGE_MARKERS if w in text]
    verdict = "consistent"
    why = ""
    if conf < 0.5 and over:
        verdict, why = "overstated", f"confidence={conf} 而措辞里有 {over}"
    elif conf >= 0.8 and hedge:
        verdict, why = "understated", f"confidence={conf} 而措辞里有 {hedge}"
    return {"checked": True, "verdict": verdict, "reason": why,
            "confidence": conf, "overclaim": over, "hedge": hedge,
            "note": ("判据只钉措辞与数字的**方向**（夸大/保守），不判研究内容对不对 ——"
                     "内容对错归 V。")
            }


# ---------------------------------------------------------------- 模型对象（唯一判据）

#: D 认得的模型对象：两类（外加"没接线"与"认不出"）。判据只有 :func:`model_kind` 一处。
KIND_NONE = "none"
KIND_SEAM = "seam"
KIND_CLIENT = "client"
KIND_UNKNOWN = "unknown"

#: 一次模型调用的三态。`llm_used=False` 分不出"没接线"与"接了但这次失败" ——
#: 那正是本仓三态纪律要治的折叠（`draft/52` 裁决 6 的同批要求）。
STATE_NOT_WIRED = "not_wired"
STATE_USED = "used"
STATE_FAILED = "failed"
#: 对象既没有 `ask_json` 也没有 `complete`：如实报，不许再试第三种 `hasattr`。
STATE_UNKNOWN_OBJECT = "unknown_object"


def model_kind(llm: Any) -> str:
    """这个对象是哪一类模型（唯一判据）。
    
    - `seam`：标准缝（`llmseam.LlmSeam` 一族）⇒ 走它的真 API `ask_json`；- `client`：裸 client（有
    `.complete` 的那一族）⇒ 走 `.complete` 并自行解析 JSON；- `none`：没接线（`None`）；- `unknown`：认不出。
    
    ## 为什么必须收成一处
    
    `agent_loop` / `agent_f` / `agent_d` 三条路此前各写各的 `hasattr(llm, "complete")`，而 
    `host.py:59` 的注释自己写着"（`LlmSeam` 只有 `ask`）。此前三条路各写各的，结果都一样坏"。同一个对象在三处可以判出不同结果、而"哪一处写对了"
    没有任何判据看得见 —— 所以这里收成一处，三条路（以及新写的路）都调它。
    """
    if llm is None:
        return KIND_NONE
    if callable(getattr(llm, "ask_json", None)):
        return KIND_SEAM
    if callable(getattr(llm, "complete", None)):
        return KIND_CLIENT
    return KIND_UNKNOWN


def _json_object(text: str) -> dict[str, Any] | None:
    """从一段文本里取第一个 `{...}` 并解析成对象（解析口径只此一处）。"""
    first, last = text.find("{"), text.rfind("}")
    if not (0 <= first < last):
        return None
    try:
        obj = json.loads(text[first : last + 1])
    except json.JSONDecodeError:
        return None
    return obj if isinstance(obj, dict) else None


def model_json_call(llm: Any, prompt: str, *, task_id: str = "", note: str = ""
                    ) -> tuple[dict[str, Any] | None, str, dict[str, Any]]:
    """要一份 JSON，并同时给出三态读数。返回 `(payload, text, reading)`。
    
    - `payload`：解析出来的 JSON 对象（拿不到就是 `None`）；- `text`：模型原文（失败时一般为空，坏 JSON 那一档仍有原文）；- 
    `reading`：`{"kind", "state", "reason", "model", "calls"}` ——
    `state ∈ {not_wired, used, failed, unknown_object}`，四档分开，不许折叠。
    
    ## 两条路的差别写在唯一一处
    
    缝那一路用 `ask_json`：它已经把"失败"细分成 `judge_not_wired` / `judge_over_budget` /`judge_timeout`
    / `judge_bad_json` / `judge_failed:*`（于是"哪一种失败"在读数里可读，不必自己再解析自由文本）；裸 client 那一路没有这些码，只
    能把异常与空回复如实记下。两条路都走同一个 `_json_object` 解析口径。
    """
    kind = model_kind(llm)
    reading: dict[str, Any] = {"kind": kind, "state": STATE_NOT_WIRED, "reason": "",
                               "model": "", "calls": 0}
    if kind == KIND_NONE:
        reading["reason"] = "没有接线（llm is None）"
        return None, "", reading
    if kind == KIND_UNKNOWN:
        reading["state"] = STATE_UNKNOWN_OBJECT
        reading["reason"] = (f"认不出的模型对象（{type(llm).__name__}）："
                             "既没有 ask_json 也没有 complete")
        return None, "", reading
    if kind == KIND_SEAM:
        reading["model"] = str(getattr(llm, "model_name", "") or "")
        data, call = llm.ask_json(prompt, task_id=task_id, note=note)
        reading["calls"] = 1
        text = str(getattr(call, "text", "") or "")
        problem = str(getattr(call, "problem", "") or "")
        # `call.detail` 只取一次：下面两支都要读它（`judge_not_wired` 那支原先在一条
        # f-string 里取了两次 —— 条件一次、拼进去一次，两次之间没有任何写）。
        detail_raw = getattr(call, "detail", "")
        detail = str(detail_raw or "")
        if data is not None:
            reading["state"] = STATE_USED
            return dict(data), text, reading
        # 缝这一路把"失败"细分过（`judge_not_wired` / `judge_over_budget` / `judge_timeout` /
        # `judge_bad_json` / `judge_failed:*`）：三态读数按它的词表落，不自己再判一遍。
        if problem == "judge_not_wired":
            reading["state"] = STATE_NOT_WIRED
            reading["reason"] = f"{problem}{('：' + detail) if detail_raw else ''}"
            return None, text, reading
        reading["state"] = STATE_FAILED
        reading["reason"] = f"{problem or 'judge_failed'}{('：' + detail) if detail else ''}"
        return None, text, reading
    # `client`
    reading["model"] = str(getattr(llm, "model_name", "") or type(llm).__name__)
    try:
        raw = llm.complete(prompt)
    except Exception as exc:  # noqa: BLE001 - 失败要留痕，不许打断循环
        reading["state"] = STATE_FAILED
        reading["reason"] = f"{type(exc).__name__}: {exc}"
        return None, "", reading
    reading["calls"] = 1
    text = str(raw or "").strip()
    if not text:
        reading["state"] = STATE_FAILED
        reading["reason"] = "空回复"
        return None, text, reading
    data = _json_object(text)
    reading["state"] = STATE_USED
    if data is None:
        reading["reason"] = "judge_bad_json"
    return data, text, reading


#: "账台式引用"的字面形态（`rel:` / `lit:` / `exp:` / `stmt:`）—— 与工具层、
#: `_render_claims` 用的是同一套写法。模型若引用了证据包里没有的编号，就是引入新事实。
_REF_TOKEN_RE = re.compile(r"\b(rel|lit|exp|stmt):([A-Za-z0-9_\-]+)")
#: 逐字引文的字面形态（`「…」`）。引文短于这个长度不算"引用了一句原文"。
_QUOTED_RE = re.compile(r"「([^」]{12,})」")


def invented_facts(text: str, *, known_relation_ids: Sequence[str] = (),
                   known_lit_ids: Sequence[str] = (),
                   known_quotes: Sequence[str] = ()) -> list[str]:
    """模型这段文字里有哪些证据包里没有的引用（空列表 = 干净）。

    两类都查，判据都来自证据包本身（不新造词表）：

    1. `rel:` / `lit:` 这类台账引用，编号不在证据包里 ⇒ 列出来；
    2. `「…」` 里 ≥12 字的"逐字引文"不是任何一条证据引文的连续子串 ⇒ 列出来
       （`_llm_refine` 的硬规则是"只能引用给出的 quote"，转写不算逐字引用）。

    为什么这条要落在代码里而不是只写在提示词里：提示词只是请求，
    而"不得引入新事实"是这一层的存在理由 —— 与置信度那条（`_rank_min`）同一条纪律。
    """
    out: list[str] = []
    text = str(text or "")
    rel_known = {str(x) for x in known_relation_ids}
    lit_known = {str(x) for x in known_lit_ids}
    for prefix, ident in _REF_TOKEN_RE.findall(text):
        pool = rel_known if prefix == "rel" else (lit_known if prefix == "lit" else None)
        if pool is None:
            continue                       # `exp:` / `stmt:` 不在 D 的证据包里，不判
        if ident not in pool:
            out.append(f"{prefix}:{ident}")
    quotes = [str(q) for q in known_quotes if str(q)]
    for span in _QUOTED_RE.findall(text):
        if not any(span in q for q in quotes):
            out.append(f"「{span[:24]}…」")
    return sorted(set(out))


# ---------------------------------------------------------------- 召唤号与花销读数

def current_summon_task_id() -> str:
    """这一趟召唤的号（装配层挂点）。今天没有这个 ContextVar ⇒ 如实返回空串。
    ## 为什么必须是 ContextVar，不是实例属性
    `conductor.LocalBackend._call` 的注释（`conductor.py:247-249`）自己写了理由：`resolve(role)` 按角色缓存
    实例，两个并发召唤会共享同一个对象 ⇒ 把号挂在实例上， A 的号会被 B 覆盖（静默串味：读出来的成本挂到了别人的单子上）。所以号必须按执行上下文传，与取消令牌（`cancellation._CURRENT_TOKEN`）
    同一条纪律。
    ## 读数（`R1-A1-a` 之后）
    挂点已在 `conductor.py` 落地（`current_task_id()` + 调用期 ContextVar，与取消令牌同构）⇒ 在召唤里读得到真号；不在召唤里（离
    线夹具、裸构造）读到的仍是空串。空串不是零号：读数把它写成"没有挂点"（`spend.attached=False`），绝不当成 0 花销。
    这里对两支都做兼容：`conductor.current_task_id()`（现行）优先，`cancellation.current_task_id`（若将来挪到那一支）
    兜底，都没有就空串（不抛）。
    """
    try:
        from ..conductor import current_task_id as _fn
    except ImportError:
        try:
            from ..cancellation import current_task_id as _fn  # type: ignore[no-redef]
        except ImportError:
            return ""
    try:
        return str(_fn() or "")
    except Exception:  # noqa: BLE001 - 挂点坏掉不该打断 research
        return ""


def spend_reading(store: Any, task_id: str) -> dict:
    """这一趟召唤花了多少（召唤级，以 `task_id` 为键；三态不许折叠）。
    读数直接取 `tokenmeter.usd_reading` 的口径（与 P-09 的粒度同一条）：
    | 情形 | `attached` | `usd` ||---|---|---|| 没有召唤号 | `False` | `None`（"这笔钱没有挂点"，不是花了零）
    || 有号、账上一条都没有 | `True` | `0.0`（"挂上了但还没记过账"，也不是花了零） || 有号、有账 | `True` | 汇总（与 `usd_for` 
    同一算式） |
    账本本身读不出来时给 `checked=False` + 理由（"没查成"不许折成"没花钱"）。
    ## 时点：这一格是「调用时」读的（真机回放 `R1-A2` 的口径差）
    摘要里的 `spend` 是调用时读的；账本随后还会多一条 `scope=summon` 的 settle 行（`usd=0`，note 写着 
    `… via done/ok；settle-…`）⇒ `entries` 可能比账本行数少 1，而 `usd` 不变（真机那一趟：读数 `entries=1`、账本 2 行，
    `usd` 两侧都是 0.000241）。这不是缺陷，是"读数要带时点"：判据只钉 `usd` 逐位相等，`entries` 只用于看"记过账没有"。
    """
    try:
        from ..tokenmeter import TokenMeter

        got = dict(TokenMeter(store).usd_reading(task_id))
        got["checked"] = True
        return got
    except Exception as exc:  # noqa: BLE001 - 读不出来如实报
        return {"checked": False, "attached": bool(str(task_id or "").strip()), "usd": None,
                "entries": 0, "tokens": 0,
                "reason": f"账本读不出来（{type(exc).__name__}: {exc}）⇒ 这一格没查成"}
