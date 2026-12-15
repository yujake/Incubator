"""G 的工具：论文撰写。

## 这一层唯一的核心规矩
没有引用的断言不允许进入稿件。这不是文风要求，而是本领域可信度的技术基础：数学断言的
价值完全取决于"它来自哪里"；一旦允许无引用的断言，稿件就退化成"听起来很合理"的文本，
而"听起来合理"与"有证据"之间的差距正是幻觉最容易藏身的地方。因此三条约束被做成可机械
判定的检查（`scan_claim`），并由 `schema.Document.validate` 在写入时强制执行：
1. `citations` 非空（FC-02）；
2. `evidence_kind="cross_check"` 的断言必须自带 `disclaimer`（"数值交叉验证，不构成证明"）
   —— 由结构强制，不靠人记得写（FC-22）；
3. 否定型断言必须给 `negation_kind`（FC-25，"未证明" ≠ "已证否"）。

## 本模块的入口
| 函数 | 作用 | 关键纪律 |
|---|---|---|
| `scan_claim` | 一条断言的机械检查（纯函数） | 唯一判据；G 与 H 共用同一份 |
| `compose_claim` | 构造一条合规断言 | `cross_check` 自动补 disclaimer；否定型未分类、无引用、过度声称 ⇒ 构造时抛 |
| `build_document` | 落库 + 渲染 markdown | 先过成文门（签/地基，与 `doc.write_mapping` 同一处判据 `researchbase.writing_gate`）、再逐条 `scan_claim`、再核 citations 与 proof 证据锚（四闸都过才写库） |
| `register_dependency` | 登记外部依赖（FC-23 第一道闸） | `closed` 必须用真实数据核到已入库来源 |
| `render_markdown` | 人可读渲染（FC-10 / FC-22 / FC-23 / FC-25 的呈现层） | 三分档计数、否定分类、依赖表都必须出现 |
| `list_documents` / `write_mapping` | 只读列举 / 论文对应表三份写口 | `write_mapping` 只调 `papermapping.write_package`，手抄就与渲染器逐字对不上 |

## 为什么"在构造时就抛"比"写库时才抛"重要
`schema.Document.validate` 已拦得住无引用断言，但它的报错形如"claims[3] 没有 citations"
—— 读者得自己回去数"第 3 条到底是哪句话"，而构造现场（手里正拿着那句话、那段引用）才是
信息最全的地方。写库时的 schema 是最后一道闸，不是唯一一道。
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence
from .. import claimanatomy as CA
from .. import litread as _LR
from .. import numericproof as NP
from .. import papercompile as PC
from .. import papermapping as PM
from .. import proofloc as _PL
from .. import schema as S
from .. import statementledger as SL   # 命题台账的查口（按号 / 全表→索引，只读、零模型）
from .. import textutil as T
from .. import verifications as VR
from ..store import StoreError
from .base import ToolRegistry, ToolSpec, fail, ok, tool

#: G 写稿；H 审稿（因此需要同一套判定函数 —— 审校者与撰写者必须用同一套判据，
#: 否则会出现"G 认为合规、H 认为违规"的静默分裂，而双方都不算错）；
#: D 需要读稿件的开问题清单。
#:
#: 2026-11-28（FIXFUSAGE）：**F 从这三件的角色面摘掉**（`doc.scan_claim` /
#: `doc.compose_claim` / `doc.list_documents` —— 本模块只有这三件的角色面是 `_ROLES`）。
#: 理由不是"这一趟 0 次调用"（真机读数：9 趟 / 214 次工具调用，`doc.*` 三件全 0 ——
#: 单趟 0 次只能说明这一趟没发生，说明不了归属），而是这三件服务的对象 F 根本不产：
#: `documents` 那一族（论文稿 / 论文断言）由 G 写、H 审，而 F 的产物是
#: `manuscripts/F/f-proof-<稿号>.md` 与 `attack_plans`（它的写集里没有 `documents`）；
#: `doc.compose_claim` 要的 `citations` 是文献侧的 `lit:`，F 引的是 `stmt:`。
#: 把它们摆在 F 面上，模型要么不碰（白装配），要么按工具行去写一条它不该写的断言。
#: F 那一侧的对口入口一个都没少：证明由 V 审（`verify_proof`）、依赖面由 B 读稿登记。
#: 判据：`tests/test_f_three_groups_have_one_disposition.py`（a / b / c 三条 + 反真空）。
_ROLES = ("G", "H", "D")

#: 只有 G 能写稿。H 是审校（角色面必须全只读），D 是消费者（F 已摘，见上）。
#: 把写工具的角色收窄到 ("G",) 而不是沿用 _ROLES：一旦 H 手里有
#: `doc.build_document`，"发现问题的人"与"改写稿件的人"就变成了同一个，
#: 于是"发现问题"与"掩盖问题"在结构上无法区分。
#:
#: 2026-10-24（业主最终形态「作者只写内容、登记由收方读稿产生」，与 V 读 F 的手稿再签字
#: 同一个逻辑）：`doc.register_dependency` 的写侧仍然只有 G —— 依赖边由 B 读 F 的证明手稿
#: 登记（`B.register_statement(proof_manuscript=...)`，落库走秘书那一条正路），
#: F 不直接写 `dependencies`。这里刻意不把 F 加进来：作者不写台账。
_WRITER_ROLES = ("G",)

#: `cross_check` 类断言必须自带的声明。写成常量而不是各处手打，
#: 是为了让 H 能精确匹配它 —— 若允许多种写法，审校就只能靠语义判断，
#: 而"靠语义判断"正是我们要避免的东西。
CROSS_CHECK_DISCLAIMER = "数值交叉验证，不构成证明"

#: `proof_review` 类断言必须自带的声明（业主 2026-10-12：「写论文那一档原先卡每个定理都要到
#: proof 水平，但没 Lean 显然做不到，但也要能写」）。它与上面那句同一族：读者必须在正文
#: 旁边就看到"这一档凭什么"。两档的差别只在这句话里，所以这句话不许被合并成一句。
PROOF_REVIEW_DISCLAIMER = "逐行审阅过的证明，未经机器检查"

#: 证据档位 → 那一档必须自带的声明（没有的档给空串）。一处定义，写入口与读入口共用。
DISCLAIMER_BY_EVIDENCE_KIND = {
    "cross_check": CROSS_CHECK_DISCLAIMER,
    "proof_review": PROOF_REVIEW_DISCLAIMER,
}


def _disclaimer_for(evidence_kind: str) -> str:
    """这一档要自动补的那句声明（没有这一档的要求就给空串）。"""
    return DISCLAIMER_BY_EVIDENCE_KIND.get(str(evidence_kind), "")


def wording_ceiling() -> tuple[str, ...]:
    """允许「定理 / 证明 / 必然」这类措辞的证据档位（唯一口径，两处消费者共用）。
    
    业主 2026-10-12 的口径（逐字）：「比如写论文那一档原先卡每个定理都要到 proof 水平，但没 Lean 显然做不到，但也要能写」。
    
    两档：
    
    - `proof` 永远在：检查器核过的证明，任何模式下都是最高一档；- `proof_review` 只在 Lean 开关关掉时在：那一档说的是"一份逐行审阅过的证明（`statements.proof_text`
    + V 签「成立」）"，是关掉 Lean 之后能达到的最高证据。开关开着时它不在这一档里 —— 老套路不变：只有检查器说过的才算证明，「逐行审阅过」仍然低于 `proof`，
    用了那些措辞照样判 `overclaim`。
    
    开关读不出来（设置文件写坏）时按开着处理（保守方向）：那一边会误报，而误报是可修的；反方向的漏报会让"数值/审阅"悄悄冒充"证明"。
    """
    kinds = ["proof"]
    try:
        from .. import settings as SET

        if not SET.lean_enabled()[0]:
            kinds.append("proof_review")
    except Exception:  # noqa: BLE001 —— 读不到开关就按开着（保守），见 docstring
        pass
    return tuple(kinds)


#: 视为"过度声称"的措辞。`evidence_kind != "proof"` 的断言里出现这些词即报。
#: 这份清单必须显式列出：隐含的判据无法被审阅、无法被反驳。
#:
#: `R4` 组 7⑤ 的未落地记录（重要，别照"并集"直接合）：曾按"与
#: `agent_d/_support._OVERCLAIM_MARKERS` 合并成并集（9 + 7 − 1 = 15 词）落过一版，
#: 实测打破了两条既有判据 ⇒ 已回滚：
#:   - `tests/test_paper_pack.py::test_claim_strength_ignores_a_theorem_name_and_a_negation`
#:     逐字要求"定理名不算过度声称"，而并集里的 `定理` 直接与它冲突；
#:   - `tests/test_core_audit_efgh.py::test_module_selftest_exits_zero[agentflow.agent_g]`
#:     也红了（自检夹具里的文本被新词命中）。
#: ⇒ 两份清单不是冗余：本表判"非 proof 断言正文里的说满措辞"（点定理名在这里合法），
#: `_support` 那份判"措辞 × confidence"（S-09，另一个消费者、另一套语境）。
#: 要合并必须先裁"哪些词在哪一档合法"，不许盲目取并集。
OVERCLAIM_MARKERS = (
    "已证明", "证明了", "严格证明", "定理成立", "由此得证",
    "proved", "we prove", "is proved", "rigorous proof",
)

#: 证据档位的中文标签（渲染层用）。英文枚举名是给机器用的受控词表，
#: 直接出现在给人读的稿件里会让人需要额外翻译一次才能确认它没被夸大。
EVIDENCE_LABELS = {
    "proof": "形式化核验（proof）",
    "proof_review": "逐行审阅（proof_review）",
    "cross_check": "交叉验证（cross_check）",
    "heuristic": "启发式（heuristic）",
}

#: FC-25 的四类否定。四类必须分开列：
#: "未证明"与"已证否"在数学上是两件事；"没搜过"与"搜了没有本地证据"也是。
NEGATION_LABELS = {
    "disproved": "已证否",
    "not_proved": "未证明",
    "not_searched_here": "未搜索",
    "no_local_evidence": "无本地证据",
}


# ---------------------------------------------------------------- 小工具


def _one_line(text: Any, width: int = 220) -> str:
    """单行化 + 截断：保证 markdown 表格不被打断。"""
    s = " ".join(str(text or "").split())
    return s if len(s) <= width else s[: width - 1] + "…"


def _claim_id_of(text: str, citations: Iterable[str]) -> str:
    """由内容派生一个稳定的 claim 代号。

    为什么不用自增序号：`compose_claim` 是纯函数，它不知道自己在稿件里排第几；
    让纯函数去持有全局计数器，会让"同样的输入给出不同的输出"，测试与重放都会失真。
    `build_document` 落库时会按顺序补齐 `claim-1…claim-N`（人可读、唯一定位）。
    """
    blob = "|".join([str(text or ""), *[str(c) for c in citations]])
    return "claim-" + hashlib.sha1(blob.encode("utf-8")).hexdigest()[:8]


def _coerce_page_range(value: Any) -> S.PageRange:
    """把 (start, end) / dict / "pp. 45-46" / PageRange 统一成 `PageRange`。

    刻意复用 `textutil.parse_page_range` 而不是自己写一套解析：
    页码口径若有两份实现，就会在"某本书的页码写法特殊"时静默分叉。
    """
    if value is None:
        return S.PageRange()
    if isinstance(value, S.PageRange):
        return value
    if isinstance(value, Mapping):
        return S.PageRange.from_dict(dict(value))
    if isinstance(value, str):
        return T.parse_page_range(value)
    if isinstance(value, (list, tuple)):
        if len(value) == 1:
            return S.PageRange(start=int(value[0]), end=int(value[0]))
        if len(value) == 2:
            s, e = int(value[0]), int(value[1])
            return S.PageRange(start=s, end=e, label=f"pp. {s}-{e}")
    raise ValueError(f"page_range 无法解析：{value!r}（支持 (start,end) / dict / 'pp. 45-46' / PageRange）")


def dependencies_for_doc(drows: Iterable[Mapping[str, Any]], doc_id: str) -> list[dict]:
    """筛出属于某份稿件的依赖行。

    归属判据是 `used_by` 的前缀（`"doc:0001"` 或 `"doc:0001#claim-3"`），
    与 `schema.Dependency.used_by` 的文档约定一致。集中在这里而不是各处
    自己 `startswith`：口径分叉会让"某份稿件的依赖"在两处给出不同的集合，
    而依赖集是 FC-23 的核心，不许有两份答案。
    """
    prefix = f"doc:{doc_id}"
    out: list[dict] = []
    for r in drows:
        u = str(r.get("used_by") or "").strip()
        if u == prefix or u.startswith(prefix + "#"):
            out.append(dict(r))
    return out


def resolve_out_path(
    root: Path, out_path: Any, doc_id: str, default_subdir: str
) -> tuple[str, Path]:
    """把 out_path 解析成工作区内的绝对路径，并返回 (相对路径, 绝对路径)。
    
    越界一律拒绝（而不是"写到外面再警告"）：工作区边界是沙箱契约的一部分，允许一次越界写就等于承认这个边界可以被绕开。用 `resolve()` 之后再
    `relative_to()` 判断，而不是靠字符串 `..` 检查 —— 后者会被符号链接绕过。
    
    ## 为什么它是公开的（`draft/37` §118）
    
    `D.write_report` 原先自己写 `Path(out_path)` —— 相对路径于是按「进程当前目录」解析。T2 第 1 趟真机：主控传 
    `out_path="out\\review\\D-analysis.md"`（工作区内的合法落点），文件却写到了 
    `agentflow/out/report/D-analysis.md`（工作区根相对）（进程 cwd），「整个交付物静默离开工作区」，而那一趟记的是 
    `outcome=ok`。同一条规则不能有两份实现（那正是"两份判据必然漂移"），所以它在这里公开，由角色方法直接复用。
    """
    raw = str(out_path) if out_path else f"{default_subdir}/{doc_id}.md"
    p = Path(raw)
    absolute = p if p.is_absolute() else (root / p)
    try:
        absolute = absolute.resolve()
        rel = absolute.relative_to(root.resolve())
    except ValueError as e:
        raise ValueError(
            f"out_path 越界：{raw!r} 不在工作区 {root} 内（{type(e).__name__}）。"
            "稿件只允许写在工作区里 —— 这是沙箱边界，不是建议"
        ) from e
    return str(rel).replace("\\", "/"), absolute


# ---------------------------------------------------------------- 断言检查


def scan_claim(claim: Mapping[str, Any]) -> dict:
    """对一条断言做可判定的机械检查（转发 `claimanatomy.validate_claim`）。
    返回 ``{"ok": bool, "findings": [{kind, level, message, evidence}], "checked": True, ...}``。
    `findings` 里的 `kind` 与 :data:`agentflow.schema.FINDING_KINDS` 同词表 ——这样 H 的审校发现与 G 的自检发现是同一批类
    型，可以互相印证，而不会出现"G 自查用一套名字、H 审查用另一套"的分裂。
    ## 判据只有一份（本函数现在只是适配层）
    字段级与交叉轴的判据全部在 :mod:`agentflow.claimanatomy`（`CLAIM_FIELDS`是一张可被文档生成与 CLI 读取的声明表）。本函数只做两件事：① 
    把 `ClaimIssue.code` 翻成 `FINDING_KINDS` 的受控词（下游只认后者）；② 把结论压成 
    `ok / error_count / warning_count` 的旧形状。它不再自己写任何一条检查 —— 这里曾经有过第二份实现，而"两份判据必然漂移，漂移的后果是 G 认为合规、
    H 认为通过，且没有任何报错"（FC-03 / INVENTORY 4.5#10）。
    三态纪律：`unknown_status_axis`（判定"判不了"）不计入 `error_count`，但会原样出现在 `findings` 里，并由 `decided` 位单独传出
    ——"字段缺失"与"字段非法"与"检查器没跑成"必须能分开。
    """
    spec = CA.validate_claim(claim)
    findings: list[dict] = []
    for issue in spec.issues:
        findings.append(
            {
                "kind": _finding_kind_of(issue),
                "level": issue.level,
                "message": issue.message,
                "evidence": issue.evidence,
                "code": issue.code,
                "family": issue.family,
                "field": issue.field_name,
            }
        )
    errors = [f for f in findings if f["level"] == "error"]
    return {
        "checked": spec.checked,
        "claim_id": spec.claim_id,
        "ok": not errors,
        "findings": findings,
        "error_count": len(errors),
        "warning_count": len([f for f in findings if f["level"] == "warning"]),
        # 三态第三态：`decided=False` 时 `undecided_reason` 必非空。
        # 只暴露布尔会让调用方把"判不了"读成"判过、没问题"。
        "decided": spec.decided,
        "undecided_reason": spec.undecided_reason,
        "status_axis": spec.status_axis,
        "checked_fields": list(spec.fields_used),
        "revision_hash": spec.revision_hash,
    }


#: `ClaimIssue.code` → `schema.FINDING_KINDS` 的受控词（唯一的映射处，FC-03）。
#: 为什么需要这一层：`claimanatomy` 的 code 是判据层的词，而 `review_findings.kind` 是落库
#: 层的词（`schema.FINDING_KINDS`，`schema.py` 在禁 AI 区、不能加成员）—— 两者必须能对上，
#: 否则 H 的发现落库时会被 schema 拒。映射：缺字段 / 数值证据不齐 / 受控声明没写或写错 →
#: `unsupported_claim`；取值非法 / 检查器没跑成 → `garbled`；`inconsistent_status` /
#: `overclaim` → `overclaim`；轴未知 / 字段未声明 → `scope_drift`；重复 id / 生命周期不完整
#: → `inconsistent_number`。
_FINDING_KIND_OF_CODE: dict[str, str] = {
    "missing_field": "unsupported_claim",
    "empty_required": "unsupported_claim",
    "bad_enum": "garbled",
    "bad_type": "garbled",
    "inconsistent_status": "overclaim",
    "unknown_status_axis": "scope_drift",
    "undeclared_field": "scope_drift",
    "duplicate_claim_id": "inconsistent_number",
    "checker_error": "garbled",
    # `draft/39` §3.8 的 8 族各自独立成 code 之后（族号要能直接印在拒信里），
    # 这四条必须在这里逐条登记 —— 未登记的 code 会显式失败（见 `_finding_kind_of`），
    # 而那是故意的：兜底成 `garbled` 会让"新增 code 忘了登记"静默通过。
    "overclaim": "overclaim",
    "incomplete_numeric_evidence": "unsupported_claim",
    "missing_disclaimer": "unsupported_claim",
    "lifecycle_incomplete": "inconsistent_number",
    # 「2026-10-15 补登记」：`uncontrolled_disclaimer` 是 `claimanatomy` 在 2026-10-13（无 Lean T2 的真机）
    # 新加的 code，它登记进了 `CLAIM_FAMILY_BY_CODE`（族 5）与 `test_lean_switch`，却漏了这里 ⇒ 落据那一步
    # 抛 `KeyError`，于是 `build_document` 整条失败（G 渲染不出稿件），而盘上看起来只是"G 拒绝了这次调用"。
    # 为什么是 `unsupported_claim` 而不是 `garbled`：它判的是"这条断言声称的那一档凭什么没被那受控的一句
    # 承诺住" —— 与 `missing_disclaimer` 同族同义（族 5），区别只在"没写"与"写错了"，两者该改的栏是同一个；
    # 落 `garbled`（"表述无法解析"）会把"声明不对"读成"读不懂"，下游按 kind 分档 ⇒ 分错档。
    # 教训：这张表"未登记就当场炸"，而这次炸在 G 的渲染上、不在判据自己身上；现在的防线是
    # `tests/test_claimanatomy.py` 里那条按 `CLAIM_FAMILY_BY_CODE` 逐 code 对账的判据。
    "uncontrolled_disclaimer": "unsupported_claim",
}


def _finding_kind_of(issue: "CA.ClaimIssue") -> str:
    """把判据层的 code 翻成落据层的受控词；未登记的 code 显式失败。

    为什么未登记就抛而不是兜底成 `garbled`：兜底会让"新增了一个 code 却忘了
    登记映射"这件事静默通过，于是 H 端的发现会带着一个语义不对的 kind
    落库 —— 而 kind 是审校分档的判据。宁可当场炸。
    """
    kind = _FINDING_KIND_OF_CODE.get(issue.code)
    if kind is None:
        raise KeyError(
            f"claimanatomy 的 code {issue.code!r} 没有登记到 schema.FINDING_KINDS 的映射。"
            f"新增 code 时必须同时更新 _FINDING_KIND_OF_CODE（已知 = {sorted(_FINDING_KIND_OF_CODE)}）"
        )
    if kind not in S.FINDING_KINDS:  # pragma: no cover - 防御：映射表写错就炸
        raise AssertionError(f"映射出的 finding kind {kind!r} 不在 schema.FINDING_KINDS 里")
    return kind


# ---------------------------------------------------------------- 引用存在性（FC-02 第二道闸）
# 这一节是 `scan_claim` 的补集：后者只查"有没有引用"（形状），查不出"引用的东西在不在"
# （存在性）。`register_dependency` 早就对 `status='closed'` 用真实数据核过来源，而
# `build_document` 此前没有这道闸 —— `citations=["lit:9999"]` 能通过全部检查、写库、渲染，
# 直到 `verify` 事后才报 `dangling_citation`。引用前缀 → 它必须存在于哪张表，与
# `verify.py` 的 `dangling_citation` 同口径（`partition(":")` 取前缀、`split("#")` 去页码
# 后缀）：写入期比审计期更严可以，两处对同一个字符串给出不同结论则不行。这张表从唯一声明面
# `schema.CITATION_PREFIXES` 派生；改前它与 `verify.CITATION_KINDS`、`gates.gate_g2` 的内联
# 前缀是三处各写一份，`stmt:` 加进一处之后其余两处各自自洽 —— 没有任何读数会响。
_CITATION_TABLES: dict[str, str] = dict(S.CITATION_PREFIXES)


def citation_prefix_examples() -> str:
    """引用前缀的用法示例串（`rel:<id>` / `lit:<id>` / …），按声明面的次序生成。
    
    唯一来源是 `_CITATION_TABLES`（= `schema.CITATION_PREFIXES`）：这一串出现在两处面向模型与读者的声明面上 —— 工具 
    `doc.build_document` 的 JSON schema 里`claims[].citations` 那一格的 `description`，以及渲染出来的稿件
    "0. 阅读须知"的第 1 条。两处各写一份的后果实测过（题 19，2026-10-07 所有者裁定 A）：
    
    - 工具面那一格只举了 `lit:` / `stmt:` / `doc:`；- 渲染说明只举了 `rel:` / `lit:` / `exp:`。
    
    一个模型照着其中任一处去写，都看不到另外几个前缀是合法的（`stmt:` 缺席时"引我们自己的命题"这条写法根本不可见），而没有任何读数会响。所以两处都改成从声明面派生：这
    里按 `_CITATION_TABLES` 的次序逐个生成，改口径只有一处可改。
    """
    return " / ".join(f"`{prefix}:<id>`" for prefix in _CITATION_TABLES)

# `doc:` 是唯一不能只靠下面那条通用存在性检查的一档：通用检查只比 `ref`，而
# `citation_ref_parts` 把 `#` 之后切掉了 ⇒ 那样只会核"稿件在不在"，断言与哈希
# 都不看，于是过期哈希会被静默接受（比"错误拒收"更坏）。所以 `doc:` 单独走
# `_doc_citation_problem` 的三段检查：三段判据的唯一实现是
# `signatures.doc_ref_verdict`（题 5/5a —— 写入期与审计期原先各有一份，靠
# "与 `verify.py:923-961` 同口径"那句注释对齐；那句注释连同行号已经作废，
# 现在两侧调的是同一个函数，改口径只有一处可改）。
#
# `stmt` / `doc` 的来历（`R-03` / `draft/49` 裁"方案 A"、主控 2026-10-07 裁 2）：
# 两者都是合法引用档（`stmt:` 引我们自己的命题、`doc:` 引本文档内的另一条断言），
# 而它们此前的形态都是"写入期与审计期各认一半"（`doc:` 曾写入期拒、审计期认）——
# 那正是把这张表并入 `schema.CITATION_PREFIXES` 的理由；逐条历史理由现在是这条
# 派生关系的注释，而不是第二份字面量。

#: 裸号（不带前缀的编号）在这张表里不认。
#:
#: 现算证据（2026-10-07，`temp/b_probe_citation_shapes.py` / `b_probe_bare_ids_where.py`）：
#: 两个真实根下 `documents.claims[].citations` 共 593 条引用，全部带前缀
#: （`exp` 382 / `lit` 193 / `rel` 18），裸号 0 条；F 的 `cites` 共 20 条、也全是
#: `lit:`。真机上确实存在裸号的地方只有 4 个字段名自己就钉死了表的 id 列表：
#: `search_requests.result_lit_ids`（→ literature）、`relations.concept_ids` 与
#: `concepts.related_concepts`（→ concepts）、`conjectures.experiment_ids`（→ experiments）
#: —— 那些字段不走本函数，它们的"表"由字段名决定。
#:
#: 所以在这条引用面上裸号没有可定的表：`citations` 是一个混合列表，
#: 元素本身不说自己属于哪张表。让它"按顺序试"（先试 stmt 再试 lit）会静默错配
#: —— 同一个 `0004` 在 A 项目是文献、在 B 项目是命题。宁可不认，也不猜。
_CITATION_BARE_NUMBER = re.compile(rf"^{S.ID_OR_LEGACY_PATTERN}$")


class DocToolError(ValueError):
    """带结构化明细的校验失败（`guard_result` 会把它原样透出）。

    为什么不能只用裸 `ValueError`：`guard_result` 只能把它压成一句话，
    而"到底哪几条引用不存在"必须逐条列给调用方 —— 只说"校验失败"，
    G 就得自己去猜是哪一条断言、哪一个代号。
    """

    def __init__(self, message: str, *, kind: str = "validation_error", details: Mapping[str, Any] | None = None):
        super().__init__(message)
        self.kind = kind
        self.details: dict[str, Any] = dict(details or {})


def citation_ref_parts(citation: Any) -> tuple[str, str]:
    """把一条 citation 拆成 `(前缀, 代号)`。

    这里是转发，不是实现：唯一实现在 `agentflow.textutil.citation_ref_parts`
    （`P-5` 把两份实现合成了一份）。转发体刻意只做"取到别处的对象并原样调用" ——
    在转发之外补默认值、吞异常或改返回值，就等于又长出一份语义不同的实现，
    而那正是 `P-5` 要消掉的东西（`lint_rules` 的 R003 也按这个形状识别转发）。

    曾经这里是第二份实现（抄了 `verify.py` 的 `dangling_citation` 内联解析），
    并带着一条"待修"注释。现在 `verify.py` 与这里调的是同一个函数：改口径只需改一处，
    而且"G 认为合法的引用"与"verify 认为悬空的引用"在结构上不可能再分家。
    """
    return T.citation_ref_parts(citation)


def _doc_citation_problem(raw: str, rows_of: Callable[[str], Iterable[Mapping[str, Any]]]) -> str:
    """`doc:` 内部引用的判定（空串 = 通过）。
    两种形状（业主 2026-10-09 的裁定，见 `signatures.doc_ref_verdict` 的 docstring）：
    - `doc:<稿件>#<断言>@<内容哈希前 16 位>` —— 引某条断言（三段式，`@哈希` 可省）；- `doc:<稿件>` / `doc:<稿件>@<内容哈希前 16 位>` —— 引我
    方那份手稿的整体成果。此前这一档被判"形状不对"⇒"用手稿里的成果"只剩"在正文里从零重搭"一条路。
    唯一实现在 `agentflow.signatures.doc_ref_verdict`（题 5/5a 把写入期与审计期原先各一份的三段逻辑合成了一份：两份各判一次时，漂了没有任何地方会报）。
    本函数只做两件事：把"查稿件"的能力递给那一份实现，再把判定码翻成一句人话。它不再自己解析、不再自己算哈希 —— 那样就等于又长出一份三段逻辑。钉了哈希就要对上：改稿之后旧引用必须失效（只看"稿件
    还在"会让一份改过的稿件继续被旧哈希引着，而那正是 `draft/30` §T4-A 设计这几段要防的事）；而两段式没钉版本是合法的一档（读数里 `pinned=False` 看得见）。
    写入期只判这几段，刻意不判"目标稿件必须 `accepted`"（`draft/68` 题 12 选 A：两侧保持不对称）—— 写稿阶段要能引一份还在审的稿子（否则"边写边审"会被挡住）；那一条是
    审计期独有的内容政策（`draft/29` §8.5 第 1 条）。两侧共用（`signatures.doc_ref_verdict`），调用方档不在那里 —— 见那个函数的 docstring。
    """
    from .. import signatures as SIG  # 惰性：与 `:1390` 同一处依赖，不新增模块级边

    verdict = SIG.doc_ref_verdict(raw, lambda did: next(
        (r for r in rows_of("documents") if str(r.get("doc_id")) == str(did)), None))
    if verdict.code == SIG.DOC_REF_BAD_SHAPE:
        return ("内部引用形状不对：引某条断言应为 "
                f"doc:<稿件>#<断言>@<内容哈希前 {SIG.REF_HASH_LEN} 位>；"
                "引我方那份手稿的整体成果写 doc:<稿件>（想钉版本就写 "
                f"doc:<稿件>@<内容哈希前 {SIG.REF_HASH_LEN} 位>）")
    if verdict.code == SIG.DOC_REF_NO_DOC:
        return f"documents 表里没有 doc_id={verdict.doc_id!r}"
    if verdict.code == SIG.DOC_REF_NO_CLAIM:
        return f"稿件 {verdict.doc_id} 里没有断言 {verdict.claim_id!r}"
    if verdict.code == SIG.DOC_REF_STALE:
        return (f"钉的是 {verdict.pinned_hash}，而稿件 {verdict.doc_id} 当前内容是 "
                f"{verdict.current_hash} ⇒ 改稿之后旧引用失效（不许静默沿用）")
    return ""


#: "正式论文"的那一格（`documents.kind` 的取值）。两阶段口径靠它分档
#: （业主 2026-10-09：「研究手稿阶段可以互相引用，正式论文阶段只能引用真实论文，
#: 正式论文中手稿内容不可直接引用，必须重建」）。词表真身是 `schema.DOC_KINDS`，
#: 这里只写"哪一个是正式论文"——不另抄一份词表（抄了就会漂）。
FORMAL_PAPER_KIND = "paper"

#: G 能「建」的稿件 kind（`doc.build_document` 的模型面 enum）：`schema.DOC_KINDS` 去掉
#: D 的研究稿那一档 `research`。
#:
#: 为什么不是 `list(S.DOC_KINDS)`：`kind=research` 是读侧的判别键（`agent_d._support`
#: 的 `report_landing_reading` 数 `kind=research` 的行、「不看路径」；探针见
#: `temp/teachpatch-dresearch/REPORT.md` §④）—— G 的 build 面能造它，就等于让
#: "这一行是不是 D 的报告"可被伪造，而伪造不会被任何读数抓住（探针实测：G 造出来的
#: 那一行会让 `report_landing_reading` 的 `landed` 记 1）。research 行只由 D 的
#: `write_report` → `record_research_report` 落。
#:
#: `doc.list_documents` 的 kind 仍是 `list(S.DOC_KINDS)`：那一格是「读面」（"这张表里
#: 有什么"），而 D / H 也拿这个工具 —— 遮住 `research` 会让 D 的工具面与 D 的
#: 教法（研究稿落 `kind=research`）当场打架。写面收口、读面派生。
BUILDABLE_DOC_KINDS = tuple(k for k in S.DOC_KINDS if k != S.RESEARCH_DOC_KIND)



def check_citations(
    rows_of: Any, claims: Sequence[Mapping[str, Any]], *,
    citing_kind: str = "") -> dict:
    """逐条核对 citations 指向的对象真的存在。
    ==============================  ============================================调用方式                          返回
    ==============================  ============================================`rows_of` 是读表函数             `checked=True`，
    `missing` 可能为空（=都查过了）`rows_of is None`（没有 store）  `checked=False`，不得读成"引用都存在
    "==============================  ============================================`rows_of(table) -> 行序列`：给的是读表能力而不是 store 实例，这
    样它既能在事务内用 `tx.rows` 跑（拿到一致的快照），也能被单测直接喂假表。`citing_kind`：两阶段口径（业主 2026-10-09 逐字）- 研究手稿阶段（`note` / `survey` 等）：可以互相引用我方手稿 —— `doc:<稿件>`（引整体成果）与三段式`doc:<稿件>#<断言>@<哈希>` 都合法（后者更精确、能钉版本）；- 正式论文（`kind="paper"`）：只许
    引真实论文（`lit:`）。`doc:` 一律拒，理由写明"手稿里的内容要进论文必须在正文里重建"—— 重建出来的东西再以`stmt:` / `exp:` / `rel:` 落台账、被论文引用（`closing.PAPER_LEDGER_PREFIXES`
    要的正是这三种）。- 没给 `citing_kind`（历史调用点/单测）⇒ 只判形状与存在性（老行为逐字不变）。返回 ``{"checked", "reason", "missing": [{claim_id, citation, kind, ref, why}],"resolved": n, "doc_whole": [...], "doc_unpinned": [...]}``。
    后两格是读数（两阶段口径之后才有意义）：`doc_whole` = 引"我方那份手稿的整体成果"的那些引用（两段式）；`doc_unpinned` = 其中没钉版本的那些 ——没钉版本是合法的，但"改稿之后旧引用不会失效"这件事必须看得见，不许
    与"钉过了"混作一谈。
    """
    if rows_of is None:
        return {
            "checked": False,
            "reason": (
                "没有 store ⇒ **没法核对引用是否存在**。这是'没查'，"
                "不是'引用都存在'（两者折叠会让假引用静默落库）"
            ),
            "missing": [],
            "resolved": 0,
            "doc_whole": [],
            "doc_unpinned": [],
        }

    # 只把用得到的表读出来，且每张表只读一次（引用多时不做 O(n²) 扫描）。
    id_sets: dict[str, set[str]] = {}
    missing: list[dict] = []
    whole_docs: list[str] = []
    unpinned_docs: list[str] = []
    resolved = 0
    for i, c in enumerate(claims, 1):
        c = c or {}
        cid = str(c.get("claim_id") or f"claim-{i}")
        for raw in c.get("citations") or []:
            # 一条引用的字符串形态与（前缀, 代号）只算一次：下面每一支都要用它们。
            raw_s = str(raw)
            kind, ref = citation_ref_parts(raw_s)
            table = _CITATION_TABLES.get(kind)
            if table is None:
                # 未知前缀：`verify` 对历史数据记 warning，但新写的稿件没有
                # 理由带一个谁也核不了的前缀 ⇒ 写入期 fail-closed。
                #
                # 裸号与"未知前缀"分开报（`R-03` 的三态）：`citation_ref_parts("0004")`
                # 会把整串当 `kind`，于是它也落进这一支 —— 但处置不同：
                # 未知前缀要人确认"这个前缀该不该加进词表"，而裸号只要写成
                # `stmt:0004` 就立刻合法（表由前缀定，不由顺序试）。
                # 两种情形在读数上必须分得开，否则调用方会去改一个没错的前缀词表。
                why = (
                    (f"{raw_s!r} 是裸号、没有 kind ⇒ 无法定表（`citations` 是混合列表，"
                     f"元素自己不说属于哪张表）⇒ 写成带前缀的形态，例如 `stmt:{raw_s}`"
                     f"（引我们自己的命题）或 `lit:{raw_s}`（引一篇文献）；"
                     f"可选前缀：{sorted(_CITATION_TABLES)}"
                     f"（注意 `doc:` 是三段式：`doc:<稿件>#<断言>@<内容哈希前 16 位>`）")
                    if _CITATION_BARE_NUMBER.match(raw_s.strip())
                    else (f"前缀 {kind!r} 无法识别（应为 {sorted(_CITATION_TABLES)}）"
                          "⇒ 无法核对存在性")
                )
                missing.append(
                    {
                        "claim_id": cid,
                        "citation": raw_s,
                        "kind": kind,
                        "ref": ref,
                        "why": why,
                    }
                )
                continue
            if kind == "doc":
                # 两阶段口径（业主 2026-10-09）：正式论文里不许直接引我方手稿。
                if str(citing_kind) == FORMAL_PAPER_KIND:
                    missing.append(
                        {
                            "claim_id": cid,
                            "citation": raw_s,
                            "kind": kind,
                            "ref": ref,
                            "why": (
                                "正式论文里不许直接引我方手稿（业主 2026-10-09："
                                "「正式论文阶段只能引用真实论文，正式论文中手稿内容不可"
                                "直接引用，必须重建」）⇒ **手稿里的成果若要用，只可在论文"
                                "正文里重建**：在正文里把那条内容重新立起来（自己的表述 + "
                                "自己的证据链），重建出来的东西再以 `stmt:` / `exp:` / "
                                "`rel:` 引它变成的台账行；要引真实论文写 `lit:`。"
                                "重建前先用 `C.proof_chain` 找这条成果的最短证明依赖链"
                                "（业主 2026-10-09：「这样重建会变轻松」）"
                            ),
                        }
                    )
                    continue
                # 内部引用分两档：三段式引某条断言、两段式引我方那份手稿的整体成果。
                # 通用检查只看得到第一段 ⇒ 单独一支（`_doc_citation_problem`）。
                problem = _doc_citation_problem(raw_s, rows_of)
                if problem:
                    missing.append(
                        {
                            "claim_id": cid,
                            "citation": raw_s,
                            "kind": kind,
                            "ref": ref,
                            "why": problem,
                        }
                    )
                else:
                    resolved += 1
                    from .. import signatures as SIG

                    reading = SIG.doc_ref_reading(raw_s)
                    if reading.get("whole"):
                        whole_docs.append(raw_s)
                        if not reading.get("pinned"):
                            unpinned_docs.append(raw_s)
                continue
            if table not in id_sets:
                # 2026-11-22（DATAHYGIENE）：`eval_results` 已退役（不在 `TABLES` 里、
                # 在 `RETIRED_TABLES` 里）。这里不许 `S.TABLES[table]` ——
                # 那会让一条历史 `eval:` 引用以 `KeyError: 'eval_results'` 的形态
                # 变成 `kind="unexpected"` 的工具故障，而不是受控的
                # `dangling_citation`。行仍然读（store 的读侧宽容），形状从退役登记取：
                # 有那份历史文件 ⇒ 引用可能命中；没有 ⇒ 照旧报悬空。
                spec = S.TABLES.get(table) or S.RETIRED_TABLES.get(table) or {}
                field = str(spec.get("id_field") or "")
                id_sets[table] = {str(r.get(field)) for r in rows_of(table)}
            if ref and ref in id_sets[table]:
                resolved += 1
            else:
                _idf = str((S.TABLES.get(table) or S.RETIRED_TABLES.get(table) or {})
                           .get("id_field") or "")
                missing.append(
                    {
                        "claim_id": cid,
                        "citation": raw_s,
                        "kind": kind,
                        "ref": ref,
                        "why": f"{table} 表里没有 {_idf}={ref!r}",
                    }
                )
    return {
        "checked": True,
        "reason": (
            f"已核 {resolved + len(missing)} 条引用（{resolved} 条命中真实行）；"
            + (f"**{len(missing)} 条指向不存在的东西**" if missing else "没有坏引用")
        ),
        "missing": missing,
        "resolved": resolved,
        "doc_whole": whole_docs,
        "doc_unpinned": unpinned_docs,
    }


def _literature_fulltext_state(
    row: Mapping[str, Any], library_root: str | Path | None
) -> tuple[bool, str]:
    """这一行 `literature` 在盘上有没有全文 ⇒ `(算不算, 不算的那一句理由)`。

    ## 改前：直接拼库根

    改前判据是 `(Path(library_root) / rel).exists()` —— 只要文件在就算"真有全文"。
    于是两种旧写法（分目录 `<号>/<名>`、带 `library/` 前缀）只要盘上有文件，
    就会被算进 `literature_with_fulltext`，而同一份 `path` 在写侧/审计与另外四条读路
    （`search.shelf` / `ocr.*` / `webui` 下载读数 / `wellformed`）已经被
    `store.library_path` 拒成「扁平落点已退役（2026-11-25 起回归 `<6位号>/<名>`）」。
    这一格是交付物 "证据够不够"的读数：宽的那一侧会让旧布局冒充"真有全文"。

    ## 改后：与唯一真身同一套判据

    `litread.resolve_literature_path` 与 `store.Store.library_path` 是同一套形态判据
    （由 `tests/test_litread_and_library_path_give_the_same_answer.py` 钉住），
    所以这里不再自己拼路径：

    - 扁平落点 + 文件在 ⇒ `True`；
    - 形状非法（扁平落点已退役 / 带 `library/` 前缀）⇒ `False`，理由逐字带 :data:`litread.RETIRED_LAYOUT_NOTE`；
    - 扁平落点但文件不在 ⇒ `False`，理由是 `file_missing`（状态说 ok 而文件没了，
      是另一种"没查成"，同样不许算成"有"）；
    - 没给 `library_root` ⇒ `True`（只按 `download.status` 算），并在 `note` 里说清
      "没看盘" —— 三态：「没看」不等于「看过了、没有」。
    """
    dl = row.get("download") if isinstance(row.get("download"), dict) else {}
    if str(dl.get("status") or "") != "ok":
        return False, "`download.status` 不是 ok"
    rel = str(row.get("path") or "")
    if not rel:
        return False, "`path` 为空（这一行没记全文落点）"
    if library_root is None:
        return True, ""
    got = _LR.resolve_literature_path("", library_root, rel)
    if got.path is not None:
        return True, ""
    return False, (got.reason or f"`{rel}` 在 `library/` 下读不到")


def citation_coverage(
    rows_of: Any,
    claims: Sequence[Mapping[str, Any]],
    *,
    citing_kind: str = "",
    suggest: int = 5,
    library_root: str | Path | None = None,
) -> dict:
    """这份稿子引了哪几张表的凭据、库里还有多少可以引的东西 —— 只报数，不拦。
    ## 为什么要有这一格（T2 第 24 趟 `t2s` 的真机形态）
    那一趟：检索 2 条全 `ok`、17 篇文献全部消化、`relations` 73 条、C 跑了 3 次、 2 条实验 —— 而三份稿件的 9 条断言全引 `exp:0001`：`lit:` 0 条、
    `rel:` 0 条。收工门那一档（`closing` 的 `document_literature_citations`）读得出这个 0，但它只在 M 把那一行写进验收表时才进报告（这一趟 M 没写），而
    G/M 在写稿那一刻看不到任何数字：`build_document` 的返回值里只有落库后的那一行。
    ## 它与 `check_citations` 是两件事，不许合并
    - `check_citations` 判——引用指向的对象存不存在，fail-closed，拦下一笔写入；- 本函数只报数——引了什么、库里有什么、缺哪一类。它不拦任何一笔写入，也不改 `data`（那一行
    还要落库/算内容哈希）：读数走工具结果的 `meta`。
    ## 三态（与全项目同一条纪律）
    库读不到 ⇒ `readable=False` 且 `available` 全是 `-1`（"没查成"），不许读成"库里没有可引的东西"；`gaps` 那几句只在 `readable=True` 时才可能非空。
    返回 ``{"own", "counts", "available", "readable", "gaps", "suggest_lit","suggest_rel", "note"}``。
    """
    # 2026-11-10（业主裁定 ③）：`eval:` 也是合法 citation 前缀（`schema.CITATION_PREFIXES`
    # 早已认它，指向 `eval_results` 表）⇒ 读数必须数它，否则一条合法的 `eval:` 引用在
    # `meta.citation_coverage` 里是隐形的（审计 L2-2 的取证）。
    own: dict[str, list[str]] = {k: [] for k in ("lit", "rel", "exp", "stmt", "doc", "eval")}
    # 去重与追加共用同一个集合：原先 `str(raw) not in own[kind]` 是对已收列表的线性查找，
    # 引用多时退化成 O(n²)；顺序仍是首次出现的顺序（`own[kind]` 与 `seen_own[kind]` 同步）。
    seen_own: dict[str, set[str]] = {k: set() for k in own}
    for c in claims:
        for raw in (c or {}).get("citations") or []:
            kind, _ref = citation_ref_parts(raw)
            if kind in own:
                raw_s = str(raw)
                if raw_s not in seen_own[kind]:
                    seen_own[kind].add(raw_s)
                    own[kind].append(raw_s)
    counts = {k: len(v) for k, v in own.items()}

    def _count(table: str, key: str = "") -> int:
        try:
            rows = list(rows_of(table))
        except Exception:  # noqa: BLE001 —— 读不到就是 -1（三态，不编 0）
            return -1
        if key:
            rows = [r for r in rows if r.get(key) is True]
        return len(rows)

    try:
        lit_rows = [dict(r) for r in rows_of("literature")]
        rel_rows = [dict(r) for r in rows_of("relations")]
    except Exception:  # noqa: BLE001
        return {
            "own": own, "counts": counts,
            "available": {"literature_total": -1, "literature_processed": -1,
                          "relations": -1, "experiments": -1, "statements": -1,
                          "eval_results": -1},
            "readable": False,
            "gaps": [],
            "suggest_lit": [], "suggest_rel": [],
            "note": ("库读不到 ⇒ 这份稿子**引了几条**给得出，"
                     "**库里有多少可以引**给不出（'没查成' ≠ '库里没有'）"),
        }

    digested = [r for r in lit_rows if r.get("processed") is True]
    # 「有多少篇真的有全文」——与「登记了几篇」是两件事（T4 第 7 趟 `t4g` 的真机读数：
    # 库里 15 篇，5 条 `download.status=skipped`（后端只给了元数据、没有可下的 URL）、
    # 4 条 `content_mismatch`（落成了 HTML 壳）、2 条 `ok`、4 条 `failed`（404/403/429）
    # ⇒ 真能逐字回验的只有 2 篇，而交付物因此退化成了"证据不足的报告"）。
    #
    # 判据：`download.status == "ok"` 且 `path` 在盘上真的存在（两件都要：
    # 状态说 ok 而文件没了，那是另一种"没查成"）。判据只有一份：
    # `_literature_fulltext_state`（形态走 `litread.resolve_literature_path`，
    # 与唯一真身 `store.library_path` 同一套）；没给 `library_root` 时只按状态算，
    # 并在 `note` 里说清"没看盘"（三态：不把"没看"折成"有"）。
    n_fulltext = 0
    fulltext_refusals: list[tuple[str, str]] = []
    for r in lit_rows:
        counted, why = _literature_fulltext_state(r, library_root)
        if counted:
            n_fulltext += 1
            continue
        dl = r.get("download") if isinstance(r.get("download"), dict) else {}
        if str(dl.get("status") or "") == "ok":
            fulltext_refusals.append((str(r.get("lit_id") or ""), why))

    try:
        n_questions = len(list(rows_of("research_questions")))
    except Exception:  # noqa: BLE001 —— 读不到就说读不到（-1，不编 0）
        n_questions = -1
    with_cites = sum(1 for c in claims if isinstance(c, Mapping) and (c.get("citations") or []))
    available = {
        "literature_total": len(lit_rows),
        "literature_processed": len(digested),
        # 真有全文的篇数（`download.status == "ok"` 且盘上文件在）——
        # 与"登记了几篇"是两件事：T4 第 7 趟 `t4g` 里 15 篇只 2 篇有全文，
        # 交付物因此退化成了"证据不足的报告"。
        "literature_with_fulltext": n_fulltext,
        "relations": len(rel_rows),
        "experiments": _count("experiments"),
        "statements": _count("statements"),
        # `eval:` 指向的那张表（`schema.CITATION_PREFIXES` 的唯一声明）—— 与
        # `experiments` / `statements` 并列，同样是"库里有多少可引"。
        "eval_results": _count("eval_results"),
        "research_questions": n_questions,
    }
    # 「立了几条研究问题」与「这份稿件有几条带引文的断言」的对照（T4 第 4/5 趟的整改）。
    #
    # 两趟连着的 blocker 都是这一个形状：`t4d` 是 `retrieval_ok_rows` 5 < 6（研究问题 6 条）、
    # `t4e` 是 `document_claim_rows` 12 < 16（研究问题 16 条）—— 两档的隐式门槛都是
    # "研究问题条数"，而 M 在写稿那一刻多半没有回头数自己立了几条问题。
    # 这一格只把两个数摆在一起（读数，不拦），并说清默认门槛与两条出路
    # （把断言写够，或在验收表那一行显式声明更低的 `min` 并写明理由）。
    questions_vs_claims = {
        "research_questions": n_questions,
        "claims_with_citations": with_cites,
        # 差几条：不取负（"写得比立的多"不是缺口）；读不到研究问题表时是 -1
        # （与全项目同一条三态：-1 是"没查成"，不是"差 0 条"）。
        "short": (max(0, n_questions - with_cites) if n_questions >= 0 else -1),
    }
    suggest_lit = [
        {"lit_id": str(r.get("lit_id") or ""), "title": str(r.get("title") or "")[:110]}
        for r in sorted(digested, key=lambda r: str(r.get("lit_id") or ""))[: max(0, suggest)]
    ]
    suggest_rel = [
        {"relation_id": str(r.get("relation_id") or ""),
         "description": str(r.get("description") or "")[:110]}
        for r in sorted(rel_rows, key=lambda r: str(r.get("relation_id") or ""))[: max(0, suggest)]
    ]

    gaps: list[str] = []
    # ---- 引用对不对口（T4 第 3 趟 `t4c` 的整改；判据只有一份实现，见下）
    #
    # 那一趟：`documents/0000` 的 5 条断言里 2 条把数学教育论文当出处
    # （`lit:0000`《Promoting Problem Solving across Geometry…》/`lit:0003`《Creative
    # thinking level of visual-spatial students on geometry…》），收工门的 `citation_fit`
    # 点名了这两条，M 调了 5 次 `closing`、看到 blocker 之后仍按 met=true 收工。
    # 这一格原先只报"引了几条" ⇒ 写稿那一刻说不出"对不对口"。
    # 判据不另写一份：直接调 `closing.claim_evidence_fit`（那边 `citation_fit` 用的同一份）。
    fit_rows: list[dict] = []
    misfit: list[dict] = []
    counters = {"fit": 0, "mismatch": 0, "unjudged": 0}
    try:
        from .. import closing as CL  # 惰性：避免 `tools` ↔ `closing` 的 import 期耦合

        exps = {str(r.get("experiment_id") or ""): dict(r) for r in rows_of("experiments")}
        lits = {str(r.get("lit_id") or ""): r for r in lit_rows}
        rels = {str(r.get("relation_id") or ""): r for r in rel_rows}
        for i, c in enumerate(claims, 1):
            if not isinstance(c, Mapping):
                continue
            one = CL.claim_evidence_fit(c, exps=exps, lits=lits, rels=rels)
            counters[one["verdict"]] = counters.get(one["verdict"], 0) + 1
            row = {"claim_id": str(c.get("claim_id") or f"claim-{i}"),
                   "citations": [str(x) for x in (c.get("citations") or [])],
                   "verdict": one["verdict"], "why": one["why"]}
            fit_rows.append(row)
            if one["verdict"] == "mismatch":
                misfit.append(row)
    except Exception as exc:  # noqa: BLE001 —— 这一半算不出不影响上面那些读数
        fit_rows, counters = [], {"fit": -1, "mismatch": -1, "unjudged": -1,
                                  "reason": f"{type(exc).__name__}: {exc}"}
    if counts["lit"] == 0 and len(digested) > 0:
        gaps.append(
            f"这份稿子 0 条 `lit:` 引用，而库里已有 **{len(digested)} 篇已消化的文献**"
            f"（例：{('、'.join(x['lit_id'] + '《' + x['title'] + '》' for x in suggest_lit[:3]))}）"
            " —— 研究型手稿要引它据以立论的那几篇；`lit:` 只指真实论文"
        )
    if counts["rel"] == 0 and len(rel_rows) > 0:
        gaps.append(
            f"这份稿子 0 条 `rel:` 引用，而库里有 **{len(rel_rows)} 条关系**"
            f"（例：{('、'.join(x['relation_id'] for x in suggest_rel[:3]))}）"
            " —— C 的关系读数要能被交付物引到（用户点名过「重点考察 C」）"
        )
    if counts["lit"] == 0 and not digested:
        # 反真空：库里本来就没有可引的文献时不喊（"你没引"与"没东西可引"
        # 是两件事）—— 这件事由 `available.literature_processed == 0` 如实记着。
        pass
    if counts["lit"] > 0 and n_fulltext == 0:
        # T4 第 7 趟 `t4g` 的形态：稿子引了 `lit:`，而库里一篇可用全文都没有
        # （只有元数据行）。这不是"不许引" —— 元数据级出处是允许的；要的是正文里写明
        # 哪些结论只有元数据支撑（`draft/38` §10 五 5 的诚实边界那一档）。
        gaps.append(
            f"这份稿子引了 {counts['lit']} 条 `lit:`，而库里**一篇有可用全文的都没有**"
            f"（登记 {len(lit_rows)} 篇、已消化 {len(digested)} 篇；"
            f"`download.status` 分布见各行）—— 元数据级出处可以引，但每条结论要在正文里"
            "写明它只有元数据支撑（该写「未核到」就写「未核到」，别让元数据看起来像读过全文）"
        )
    if fulltext_refusals:
        # 旧布局 / 越界 / 文件不在三档必须分开报：三者的下一步动作不同
        # （改行 / 改行 / 补字节）。折成一句"没有全文"会让动作分不清 ——
        # 与 `store.library_path` 的两档拒信同一条纪律。
        legacy_rows = [(lid, why) for lid, why in fulltext_refusals
                       if _LR.RETIRED_LAYOUT_NOTE in why]
        escape_rows = [(lid, why) for lid, why in fulltext_refusals
                       if _LR.RETIRED_LAYOUT_NOTE not in why and "越出" in why]
        gone_rows = [(lid, why) for lid, why in fulltext_refusals
                     if _LR.RETIRED_LAYOUT_NOTE not in why and "越出" not in why]
        if legacy_rows:
            gaps.append(
                f"有 {len(legacy_rows)} 篇文献的 `path` 形状非法（扁平落点自 2026-11-25 起退役，"
                f"规范是 `<6位号>/<名>`；例：{('、'.join(lid or '?' for lid, _ in legacy_rows[:3]))}）"
                "⇒ 不计入「有全文」（与唯一真身 `store.library_path` 同一套判据）；"
                "改法：把文件放进 `library/<6位号>/`，并把该行 `path` 改成 `<6位号>/<文件名>`"
            )
        if escape_rows:
            gaps.append(
                f"有 {len(escape_rows)} 篇文献的 `path` 越出 `library/`"
                f"（例：{('、'.join(lid or '?' for lid, _ in escape_rows[:3]))}）"
                "⇒ 不计入「有全文」（工作区外的文件不算这一行的全文）"
            )
        if gone_rows:
            gaps.append(
                f"有 {len(gone_rows)} 篇文献 `download.status=ok` 而盘上那份文件不在"
                f"（例：{('、'.join(lid or '?' for lid, _ in gone_rows[:3]))}）"
                "⇒ 不计入「有全文」（状态说 ok 与字节在盘是两件事）"
            )
    if questions_vs_claims["short"] > 0:
        gaps.append(
            f"库里立了 {n_questions} 条研究问题，而这份稿件只有 {with_cites} 条带引文的断言"
            f"（差 {questions_vs_claims['short']} 条）—— 收工门那一档（`document_claim_rows`）的"
            "默认门槛就是「研究问题条数」，而「检索」那一档（`retrieval_ok_rows`）同理。"
            "两条出路：把断言写够，**或**在验收表那两行上显式声明更低的 `min` 并写明理由"
            "（声明是你写的，门槛就按你写的判）"
        )
    if misfit:
        gaps.append(
            f"这份稿子有 {len(misfit)} 条断言的引文与原文对不上"
            f"（逐条见 `misfit`：断言的实词/数字与被引来源没有交集）"
            " —— 把引文换成真的支持这条断言的那一条（或把断言改成与证据相符），"
            "别让『引了一条不相关的』冒充『有出处』"
        )

    note = ("只报数、不拦：引用的**存在性**由 `check_citations` 判（fail-closed）；"
            "这一格是把「引了什么 / 库里有什么」放到写稿那一刻看得见。"
            "`own` 里的号都是这份稿子真的写了的前缀引用（`doc:` 收在 `doc` 那一格）")
    if library_root is None:
        # 三态：没看盘 ≠ 看过了、没有。这一句是那一格"没查成"的读数（不是缺陷，
        # 但也绝不能被读成"库里的每一篇都真有全文"）。
        note += ("；`library_root` 没给 ⇒ 「有全文」那一格只按 `download.status` 算"
                 "（没看盘）")
    return {
        "own": own,
        "counts": counts,
        "available": available,
        "readable": True,
        "gaps": gaps,
        "fit": counters,
        "fit_rows": fit_rows,
        "misfit": misfit,
        "questions_vs_claims": questions_vs_claims,
        "suggest_lit": suggest_lit,
        "suggest_rel": suggest_rel,
        "note": note,
    }


def classify_proof_location(loc: object, known_ids: Iterable[Any]) -> tuple[str, str]:
    """`proof_location` 的形态分类：整个仓库只有这一份实现（`R2R2-R1`/`R2R2-R2`）。
    为什么必须只有一份：写入期（本模块的 :func:`check_proofs`）与事后门（`gates.gate_g3`）对同一个字符串必须给出同一个分类。旧版各写一套正则、
    彼此没有交叉断言，实测同一份数据 18 档里有 9 档分歧 —— 其中最难看的一档是"断言自己连 `claim_id` 都没有，
    `proof_location="claim-1:3"`"：写入期报"指向一个不存在的断言"，事后门却判成 `file:line` 并 pass。
    返回 `(kind, base)`：
    - `("self_ref", base)`：`loc` 是本文档里真实存在的 `claim_id`（裸写、或`claim_id:行号`）；`base` 是那个 
    `claim_id`。- `("cross_ref", base)`：形态是 `名字:数字`（没有点号后缀 ⇒ 不是文件名），但 `base` 不在 `known_ids`
    里。两个调用方对此处置不同、分类相同：`gate_g3` 报 error（事后分不清"忘了登记"与"根本不存在"，fail-closed）；`check_proofs` 报
    `proof_location_not_found`（写入期能说得更准）。注意：这条差别是刻意的：分类同口径 ≠ 处置同强度。- `("file", base)`：其余一切，
    当路径看。是否真的存在由调用方决定 ——`check_proofs` 要求"工作区内、盘上真实存在"，`gate_g3` 只要求"形态可解析"（它是事后门，不读盘；这层强弱
    差别同样刻意的，见 `gate_g3` 的适配说明）。
    """
    rel = str(loc or "").strip().split("#")[0].strip()
    known = {str(x) for x in known_ids}
    #: 形态 `名字:数字`（或 `名字:数字-数字`）—— 本文档内交叉引用的写法。
    is_xref_form = re.match(r"^[^:\\/]+:\d+(-\d+)?$", rel) is not None
    #: 整串是否以 `:<数字>` 收尾（切尾巴那一步与最后的 `file` 分支共用同一次判定）。
    has_tail = re.match(r"^.+:\d+(-\d+)?$", rel) is not None
    head = rel.rsplit(":", 1)[0] if has_tail else rel
    if rel in known:
        return "self_ref", rel
    if head in known:
        return "self_ref", head
    # 有"点号 + 1–6 位字母数字后缀"就当文件名（`real.lean:3` / `x.py` / `p1.py` 第 12 行）。
    looks_like_file = re.search(r"[.][A-Za-z0-9]{1,6}", rel) is not None
    if is_xref_form and not looks_like_file:
        return "cross_ref", head
    # 兜底：既没有扩展名、也没有任何路径分隔符的字符串不是文件描述
    # （`见上文所述` / `see above`）。旧版事后门把它判成 fail，写入期也报
    # `proof_location_not_found`；改成共用一份实现时这里必须先收窄，
    # 否则"抽公共函数"这一次改动会把事后门放宽（实测：旧用例
    # `test_gate_g3_rejects_a_proof_location_that_is_neither_id_nor_path` 变红）。
    if not looks_like_file and not re.search(r"[/\\]", rel):
        return "cross_ref", head
    return "file", head


def check_proofs(
    rows_of: Any,
    claims: Sequence[Mapping[str, Any]],
    *,
    workspace_root: Any = None,
) -> dict:
    """核对 `evidence_kind="proof"` 的断言真的挂在一份形式化证据上（`D-1`）。
    为什么需要它（`temp/auditD-proof-selfreport.txt` 那次复现）`check_citations` 只回答"引用的对象存不存在"。而 `evidence_kind="proof"` 这一档在写入期一条判据都没有：实
    测（`temp/r2-d1-probe.txt`）下面四种形态全部写库成功：
    ① `proof_location="PROOF-DOES-NOT-EXIST.lean:1"`（文件根本不在盘上）；② 连 `proof_location` 都不给；③ 只引 `lit:`（不引任何 `exp:` —— 没有任何实验参与过）；
    ④ 引一条 `evidence_kind="cross_check"` 的数值实验却声称 proof。四种的共同后果：`documents` 里出现一条"看起来有形式化背书"的断言，而没有任何检查器参与过；下游（报告、gates）把 
    `evidence_kind` 当证据档位读。`verify` 侧只有"引用了 `exp:` 时才查那条实验的档位"（`verify.py` 的`proof_claim_rests_on_weaker_evidence`），所以 ③ 那种"一条
    exp: 都不引"的形态连事后也查不出来。
    ==========================================  ==========================================条件
    要求==========================================  ==========================================引用的 `exp:` 行
    `result` 是 `"refutes"` 时必须是否定型断言（`is_negative` + `negation_kind="disproved"`）—— 2026-10-13 加：引一条否证当支撑此前一路过闸
    `evidence_kind == "proof"`                  必须至少有 1 条 `exp:` 引用被引用的 `exp:` 行                          `evidence_kind` 必须是 
    `"proof"`同一条断言                                  必须给出 `proof_location``proof_location`                            必须指向工作区内真
    实存在的文件；或者是本文档里真实存在的 `claim_id`（自指）==========================================  ==========================================
    第四条只证明"文件在"，不证明"文件里有那条证明" —— 那是形式化检查器（`formalgw`）的事，本函数不冒充它。
    注意：第四条曾经有个可被满足的形态缺口（`R2-R1` / `R2-R2`，重审实测）：只要 `proof_location` 长得像 `名字:数字`（例如 `not-a-claim:7`）就整条跳过，于是"指向一个不存在的断言"与"指向工作区
    外的文件"两种写法都写库成功。
    注意口径的准确说法（`R2R2-R1` 更正）：本函数与事后门 `gates.gate_g3`共用同一份形态分类实现（:func:`classify_proof_location`），但判据强度不同 ——`check_proofs` 在分类之上
    加两道（工作区包含性 + 盘上存在性），`gate_g3` 只做形态可解析（事后门，不读盘）。
    与 `check_citations` 同形：`rows_of is None` ⇒ `checked=False`（没查成，不得读成"证据都齐"）。
    返回 ``{"checked", "reason", "problems": [{claim_id, kind, detail}], "resolved"}``。
    """
    if rows_of is None:
        return {
            "checked": False,
            "reason": (
                "没有 store ⇒ **没法核对 proof 级断言的证据**。这是'没查'，"
                "不是'证据都齐'（两者折叠会让自报的 proof 静默落库）"
            ),
            "problems": [],
            "resolved": 0,
        }

    exp_rows = rows_of("experiments")
    exp_by_id: dict[str, Mapping[str, Any]] = {}
    for r in exp_rows:
        rid = str(r.get("experiment_id") or "")
        if rid:
            exp_by_id[rid] = r

    base = Path(workspace_root).resolve() if workspace_root else None
    #: `R2-R1` 修法：本文档真实存在的 claim_id 集合（唯一来源 = claims 自己）。
    #: 旧版在这一段是 `continue` —— 只要 `proof_location` 长得像 `名字:数字` 就整条跳过，
    #: 于是 `not-a-claim:7`（不存在的字符串）也报 `problems=[]` + "proof_location 都成立"。
    #: 分类本身交给 `classify_proof_location`（`gate_g3` 用同一个函数，
    #: 所以两处对同一形态给同一分类；但本函数另外加了两道强度检查，见它的 docstring）。
    known_ids = {str(c.get("claim_id")) for c in claims if (c or {}).get("claim_id")}
    problems: list[dict] = []
    resolved = 0
    for i, c in enumerate(claims, 1):
        c = c or {}
        cid = str(c.get("claim_id") or f"claim-{i}")
        exp_refs: list[str] = []
        # 一条 citation 只解析一次：原先列表推导在 `if` 与取值里各调一次
        # `citation_ref_parts`，同一个字符串被切两遍。
        for x in (c.get("citations") or []):
            ckind, cref = citation_ref_parts(x)
            if ckind == "exp":
                exp_refs.append(cref)
        # ---- 第五道（2026-10-13，无 Lean T2 的真机）：引一条否证的实验当支撑。
        # 现场：`projects/p6t2-research-20261012b` 的 exp:0002 自己的结论是 `result="refutes"`
        # （`counterexample: criterion mismatch …, mismatches: 108`），而论文的 claim-2 把它列进 `citations`
        # 当支撑用。`check_citations` 只问"引用的对象在不在"，所以这条一路写库；而按 `evidence_kind` 分档，
        # "被自己的实验否证"与"被自己的实验支持"在纸面上长得一模一样。判据：引了 `result="refutes"` 的实验 ⇒
        # 这条断言必须是否定型里"已证否"那一档（`is_negative` 且 `negation_kind="disproved"`）—— "实验否证了 P"
        # 与"P 成立"是两件相反的事，不许靠读正文才分得出来。2026-10-21：判定本体搬进
        # `verifications.opposite_direction_evidence`（FC-03：同一句话两处各写一份必然漂移），本处只保留
        # "problem 的 kind / detail"这一层翻译；判据本身与"哪一半判不了"的上界都写在那个函数里。
        for ref in exp_refs:
            row = exp_by_id.get(ref)
            if row is None:
                continue
            if VR.opposite_direction_evidence(c, row) is None:
                continue
            problems.append({
                "claim_id": cid,
                "kind": "claim_cites_a_refuting_experiment",
                "detail": (
                    f"这条断言引了 {ref} 当支撑，而 {ref} 自己的结论是 "
                    f"`result={str(row.get('result'))!r}`（否证）⇒ 引一条否证当支撑。"
                    "要么把这条断言改成否定型并写 `negation_kind='disproved'`"
                    "（'我们证否了它'），要么换一条支持它的证据；"
                    "只在正文里解释'那只是脚本内部判据的问题'不算数 —— 台账上它仍是 refutes"
                ),
            })
        if str(c.get("evidence_kind") or "") != "proof":
            continue
        if not exp_refs:
            problems.append({
                "claim_id": cid,
                "kind": "proof_claim_without_formal_experiment",
                "detail": (
                    "声称 evidence_kind='proof'，却一条 `exp:` 引用都没有 ⇒ "
                    "没有任何形式化实验参与过这条断言。proof 级证据必须指向一条"
                    "真的跑过检查器的实验行（FC-22：断言不能强于它的依据）"
                ),
            })
        else:
            for ref in exp_refs:
                row = exp_by_id.get(ref)
                if row is None:
                    # 引用不存在由 `check_citations` 报（它先跑）⇒ 这里不重复报，
                    # 只把它算作"没有可用的形式化证据"。
                    continue
                if str(row.get("evidence_kind") or "") != "proof":
                    problems.append({
                        "claim_id": cid,
                        "kind": "proof_claim_rests_on_weaker_evidence",
                        "detail": (
                            f"声称 evidence_kind='proof'，但它引用的实验 {ref} 的档位是 "
                            f"{str(row.get('evidence_kind'))!r} ⇒ 断言不能强于它的依据"
                            "（与 `verify.proof_claim_rests_on_weaker_evidence` 同一条口径，"
                            "只是提前到写入现场）"
                        ),
                    })
                else:
                    resolved += 1

        loc = str(c.get("proof_location") or "").strip()
        if not loc:
            problems.append({
                "claim_id": cid,
                "kind": "proof_claim_without_proof_location",
                "detail": (
                    "声称 evidence_kind='proof'，却没有 `proof_location` ⇒ "
                    "读者无法打开任何一个文件去复核。文件位置是形式化证据"
                    "唯一可被外部检查的锚点（`formalgw` 的检查器输出也落在这里）"
                ),
            })
            continue
        # `file:line` / `file` —— 行号部分不参与存在性判断（行号会漂，文件不会）。
        # 分类只有一份实现（`classify_proof_location`）：写入期与事后门 `gate_g3`
        # 必须对同一个字符串给同一个分类（`R2R2-R1` 的修法）。
        kind, rel = classify_proof_location(loc, known_ids)
        if kind == "self_ref":
            resolved += 1
            continue
        if kind == "cross_ref":
            # `R2-R1`：形态像交叉引用、但这个 claim_id 不在本文档里 ⇒ 报问题。
            # 旧版在这里整条 `continue`，于是"指向一个不存在的断言的锚点"写库成功。
            problems.append({
                "claim_id": cid,
                "kind": "proof_location_not_found",
                "detail": (
                    f"`proof_location={loc!r}` 既不是本文档里真实存在的 claim_id"
                    f"（本文档已知 {len(known_ids)} 个），也长得不像文件路径 —— "
                    "这种写法会让读者以为它指向本文档里的某条断言，而那条断言并不存在"
                ),
            })
            continue
        candidate = Path(rel)
        if candidate.is_absolute():
            full = candidate
        elif base is None:
            full = None
        else:
            full = base / rel
        if full is not None and base is not None:
            try:
                full.resolve().relative_to(base)
            except ValueError:
                # `R2-R2`：绝对路径与 `../` 都能"绕过"工作区 —— 旧版只判 `is_file()`，
                # 于是工作区外的文件（如 `../outside.lean`）也算"落点成立"。
                # 这是把"工作区内真实存在的文件"这句声明兑现掉，不是在放宽它。
                problems.append({
                    "claim_id": cid,
                    "kind": "proof_location_outside_workspace",
                    "detail": (
                        f"`proof_location={loc!r}` 解析到工作区之外（工作区根 {base}）⇒ "
                        "报告的可复核范围是工作区，落点跑到外面等于引用了一份读者拿不到的文件"
                    ),
                })
                continue
        if full is None or not full.is_file():
            problems.append({
                "claim_id": cid,
                "kind": "proof_location_not_found",
                "detail": (
                    f"`proof_location={loc!r}` 指向的文件在盘上找不到"
                    f"（按工作区根解析成 {full}）⇒ 这条 proof 级断言没有任何可复核的落点。"
                    "注意这一条只证明'文件在不在'，**不证明**文件里有那条证明"
                ),
            })
        else:
            resolved += 1

    return {
        "checked": True,
        "reason": (
            f"已核 {len(claims)} 条断言里的 proof 级条目；"
            + (f"**{len(problems)} 条不成立**" if problems else "证据锚与 proof_location 都成立")
        ),
        "problems": problems,
        "resolved": resolved,
    }


# ---------------------------------------------------------------- 正文写口的引用核对（GHV8-8）
#
# 2026-11-28（审计 ghv 第 8 条）：`out/package/main.tex` 是 `main.pdf` 的源文件，而它是
# G 链上唯一"只过成文门（签/地基）"的正文写口 —— `doc.build_document` 核引用与证据锚，
# `fs.write` / `fs.edit` 不核。本段把那两件判据接到 `out/package/**` 的写口上，判据一条
# 不重写：存在性交 `check_citations`，证据锚交 `check_proofs`。
#
# 为什么不能"把 claims 喂给 check_citations"了事（实测读数在 `temp/ghv8/check-cost.txt`）：
# 那两个函数的入参是 `documents` 行的 `claims`，不是正文。正文里塞一句
# `\texttt{stmt:\allowbreak999999}`（不存在的命题号）而 claims 干净时，`check_citations`
# 仍报"没有坏引用"、`mapping_reading` 仍报 `state=pass` —— 所以必须先**从正文抽出记号**
# 再喂给它，否则这道闸对交付物是真空的。

#: 正文里的台账引用记号。`\allowbreak` 是 G 在真机上实际用的断行写法
#: （`\texttt{stmt:\allowbreak000037}`；`projects/ode-cdc` 正文里 9 条全是这一形态）。
#: 不先抹掉它，抽到的就是 0 条 ⇒ 整道闸真空通过（反真空那条就是为这个形态写的）。
TEX_CITATION_TOKEN = re.compile(
    r"\b(stmt|lit|rel|exp|eval|doc)\s*:\s*(?:\\allowbreak\s*)?(\d{1,8})")


def tex_citations(tex: Any) -> list[str]:
    """从正文抽出台账引用（去重、保序）。

    只认 `前缀:号` 这一形态 —— `\cite{siegmund2016}` 那种 bib 键不在此列（它由
    `texaudit` 的 cites 那一类管），所以"引一篇真论文"不会被误判成台账引用。
    """
    out: list[str] = []
    for m in TEX_CITATION_TOKEN.finditer(str(tex or "")):
        one = f"{m.group(1)}:{m.group(2)}"
        if one not in out:
            out.append(one)
    return out


#: `paper_body_gate(origin=…)` 的两个身份：正文这次要落盘的字节是谁写进来的。
#:
#: 2026-11-28（GHV8-EDGE-1）：`doc.write_mapping` 经 `papermapping.write_appendix` 往正文
#: 补插一行 `\input{mapping-appendix}` —— 那一次 `tex.write_bytes` 落的与 `fs.write` /
#: `fs.edit` / `fs.move` 是同一个文件，所以它必须过同一道闸（此前不过：`temp/fixghv8/
#: REPORT.md` §⑧ 的「已知边界」，复算在 `temp/fixghv8edge/`）。但它补的是它自己的
#: 那一行，正文本身一个字都没动；若把这一笔判成 `body_citations_missing`，G 的正常四步
#: 动作序列（`doc.build_document` → 写正文 → `doc.write_mapping`）会在最后一步被自己的闸
#: 拦死。两端的区分要两件事同时成立：写入口身份（`origin`）+ 写入形态
#: （:func:`_framework_appendix_insertion`：落盘那一份必须与「原文 + 框架那一行」逐字相同）。
#: 只认身份等于给这个写口开一张空头豁免；只认形态等于任何"恰好只加了一行 `\input`"的
#: 调用都能冒名 —— 所以两条一起。
BODY_ORIGIN_HANDWRITTEN = "handwritten"
BODY_ORIGIN_FRAMEWORK_APPENDIX = "framework_appendix_input"


def _framework_appendix_insertion(prior: Any, after: Any) -> bool:
    """`after` 是不是「`prior` 加上框架自己那一行 `\\input{mapping-appendix}`」。

    判据只有一处实现：拿 `papermapping.appendix_input_patch`（`write_appendix` 落盘时用的
    同一个函数）对 `prior` 算一遍，逐字相同才算。另写一遍补插算法来比对，等于多出
    第二个渲染口径 —— 那种"判据与实现各算一套"的漂移在本仓库反复踩过。
    """
    if prior is None:
        return False
    patched = PM.appendix_input_patch(str(prior))
    return patched is not None and str(after or "") == patched


def paper_body_gate(
    rows_of: Any, *, root: Any, tex: Any,
    rel: str = "out/package/main.tex",
    package_dir: Any = None,
    prior: Any = None,
    origin: str = BODY_ORIGIN_HANDWRITTEN,
    mapping_rows: int | None = None,
) -> dict:
    """`out/package/**` 写口的前置判据：正文引用存在性 + 证据锚 + 反真空。

    返回 `{checked, refuse, kind, reason, citations, missing, problems,
    anti_vacuum, mapping_rows, framework_insert, details}`。`refuse=True` 的三档：

    1. `kind="dangling_citation"`：正文里有指向不存在行的记号（`missing` 逐条给出，
       措辞就是 `check_citations` 的原话）；
    2. `kind="proof_evidence_not_found"`：`documents` 里 `kind=paper` 那几行的 claims
       过不了 `check_proofs`（证据锚落到盘外 / 引的实验被降档 / 缺 `proof_location`）——
       防的是"成文之后台账变了，正文还挂着旧锚"；
    3. `kind="body_citations_missing"`（反真空）：`MAPPING.json` 已经有行，而正文一条
       台账记号都没有 ⇒ 不许把"一条引用都没有"读成"引用都对"。

    三态：`rows_of is None` ⇒ `checked=False`（没查成；与 `_paper_writing_refusal` 的
    no-store 边界同一条：没有台账就不叫"核对过"）。`package_dir` 下读不到
    `MAPPING.json` ⇒ 反真空那一问记 `anti_vacuum="no_mapping_yet"`，不拒。

    ## `prior` / `origin`：这次落盘的是谁写的字节（2026-11-28，GHV8-EDGE-1）

    默认（`origin="handwritten"`、`prior=None`）就是"正文的字节由写口自己带来"那一档，
    与 GHV8-8 落地时的行为逐字相同。`doc.write_mapping` 补插 `\\input{mapping-appendix}`
    那一趟给的是"原文 + 那一行"：`prior` 是补插前的正文，`origin` 是
    :data:`BODY_ORIGIN_FRAMEWORK_APPENDIX`。两件事同时成立时记 `framework_insert=True`，
    只免掉反真空那一问（`body_citations_missing`）—— 框架补的那一行正是"正文能指回
    台账"的入口（附录由它 `\\input` 进来），所以不能反过来判它"一条引用都没有"。
    引用存在性与证据锚照旧核：正文里手写的坏引用不能借这一趟溜过去
    （`tests/test_ghv8edge_mapping_and_move.py` 的 c 就是这一格）。

    ## `mapping_rows`：这一次调用将要写进表里的行数

    给 `doc.write_mapping` 这一档用：那一次调用在补插正文之前就写好了 `MAPPING.json`
    （`write_package` 的顺序是 json → md → 附录 → 正文），所以"表里已经有行"在正文落盘的
    那一刻为真。传 `None` 才去盘上读 `package_dir/MAPPING.json`（`fs.*` 三条写口那一档）。
    """
    if rows_of is None:
        return {
            "checked": False, "refuse": False, "kind": "", "reason": "",
            "citations": [], "missing": [], "problems": [],
            "anti_vacuum": "no_store", "mapping_rows": None,
            "framework_insert": False, "details": {},
        }
    cites = tex_citations(tex)
    #: 「这次落盘的是框架自己那一行 `\input`」—— 身份与形态两件事同时成立才算
    #: （见 :func:`_framework_appendix_insertion` 与 :data:`BODY_ORIGIN_FRAMEWORK_APPENDIX`）。
    framework_insert = (
        str(origin) == BODY_ORIGIN_FRAMEWORK_APPENDIX
        and _framework_appendix_insertion(prior, tex))
    got = check_citations(
        rows_of, [{"claim_id": f"tex:{rel}", "citations": cites}],
        citing_kind=FORMAL_PAPER_KIND)
    if not got["checked"]:
        return {
            "checked": False, "refuse": False,
            "kind": "citation_check_not_possible",
            "reason": str(got.get("reason") or ""),
            "citations": cites, "missing": [], "problems": [],
            "anti_vacuum": "", "mapping_rows": None,
            "framework_insert": framework_insert,
            "details": {"citation_check": got},
        }
    # ---- 反真空：表里已经有行，正文却一条记号都没有
    # `mapping_rows` 给了就是"这一次调用要写进表里的行数"（`doc.write_mapping` 那一档，
    # 它在补插正文之前已经写好 json）—— 那比"盘上旧表有几行"更贴近落盘那一刻的事实。
    if mapping_rows is not None:
        try:
            mapping_rows = int(mapping_rows)
        except (TypeError, ValueError):
            mapping_rows = None
    if mapping_rows is None and package_dir is not None:
        json_path = Path(str(package_dir)) / PM.MAPPING_JSON_NAME
        try:
            payload = json.loads(json_path.read_text(encoding="utf-8"))
            mapping_rows = len(PM.parse_rows(payload)[0])
        except FileNotFoundError:
            mapping_rows = None
        except (OSError, ValueError):
            # 表在盘上但读不懂：这是"没查成"，不是"没有表" —— 不拒，读数说清。
            mapping_rows = None
    if mapping_rows and not cites and not framework_insert:
        return {
            "checked": True, "refuse": True, "kind": "body_citations_missing",
            "reason": (
                f"`{rel}` 里一条台账引用（`stmt:` / `lit:` / `rel:` / `exp:`）都没有，"
                f"而 `out/package/MAPPING.json` 已经有 {mapping_rows} 行 ⇒ 这份正文"
                "没有任何一处能指回台账，读者无法从稿件追溯到「每条断言 → 证据 → 签」。"
                "这不是「引用都对」，是「一条都没有」—— 反真空下限。"
                "处置：① 正文的证据段与附录要写出该行的 `stmt:` / `exp:` 记号（附录那份"
                "由 `doc.write_mapping` 渲染，别手写）；② 若这一趟本来就还没有对应表，"
                "按四步动作序列走（`doc.build_document` → 写正文 → `doc.write_mapping`）。"),
            "citations": cites, "missing": [], "problems": [],
            "anti_vacuum": "missing", "mapping_rows": mapping_rows,
            "framework_insert": framework_insert,
            "details": {"mapping_rows": mapping_rows},
        }
    if got["missing"]:
        bad = "；".join(
            f"[{m['claim_id']}] {m['citation']!r}：{m['why']}" for m in got["missing"])
        return {
            "checked": True, "refuse": True, "kind": "dangling_citation",
            "reason": (
                f"正文 `{rel}` 里有 {len(got['missing'])} 条引用指向**不存在**的对象，"
                f"一个字节都没写：{bad}。正文是 `main.pdf` 的源文件，写一个不存在的代号"
                "等于把外部结论当成自己的结论（FC-02）—— `fs.write` / `fs.edit` / "
                "`fs.move` / `doc.write_mapping` 这四条写口共用这一个判据"
                "（`check_citations`，与 `doc.build_document` 同一份实现）。"),
            "citations": cites, "missing": got["missing"], "problems": [],
            "anti_vacuum": "ok", "mapping_rows": mapping_rows,
            "framework_insert": framework_insert,
            "details": {"citation_check": got},
        }
    # ---- 证据锚：`documents` 里 paper 行的 claims 再过一遍 check_proofs
    problems: list[dict] = []
    paper_rows = 0
    for row in rows_of("documents"):
        if str((row or {}).get("kind")) != FORMAL_PAPER_KIND:
            continue
        claims = [dict(c) for c in (row.get("claims") or []) if isinstance(c, Mapping)]
        if not claims:
            continue
        paper_rows += 1
        proof = check_proofs(rows_of, claims, workspace_root=root)
        if not proof["checked"]:
            return {
                "checked": False, "refuse": False,
                "kind": "proof_check_not_possible",
                "reason": str(proof.get("reason") or ""),
                "citations": cites, "missing": [], "problems": [],
                "anti_vacuum": "ok", "mapping_rows": mapping_rows,
                "framework_insert": framework_insert,
                "details": {"proof_check": proof},
            }
        problems.extend(proof["problems"])
    if problems:
        bad = "；".join(f"[{p['claim_id']}] {p['detail']}" for p in problems)
        return {
            "checked": True, "refuse": True, "kind": "proof_evidence_not_found",
            "reason": (
                f"这份论文在台账上的 {paper_rows} 行 claims 里有 {len(problems)} 条 proof 级"
                f"断言的证据不成立，一个字节都没写：{bad}。正文与台账必须互相指得通 ——"
                "成文之后台账变了（实验被降档 / 落点被挪走），正文不能还挂着旧锚"
                "（判据与 `doc.build_document` 同一个 `check_proofs`）。"),
            "citations": cites, "missing": [], "problems": problems,
            "anti_vacuum": "ok", "mapping_rows": mapping_rows,
            "framework_insert": framework_insert,
            "details": {"proof_check": problems},
        }
    return {
        "checked": True, "refuse": False, "kind": "", "reason": "",
        "citations": cites, "missing": [], "problems": [],
        "anti_vacuum": ("framework_appendix_input" if (framework_insert and not cites)
                        else "ok" if cites
                        else ("no_mapping_yet" if not mapping_rows else "missing")),
        "mapping_rows": mapping_rows,
        "framework_insert": framework_insert,
        "details": {"resolved": got["resolved"], "paper_rows": paper_rows,
                    "citation_check": got},
    }


def paper_body_refusal_result(got: Mapping[str, Any], rel: str = "") -> Any:
    """把 :func:`paper_body_gate` 的拒绝折成工具层的受控失败 —— 唯一形状。

    四个写口（`fs.write` / `fs.edit` / `fs.move` / `doc.write_mapping`）都经这里：
    受控码、`written=False`、`citations` / `missing` / `problems` / `anti_vacuum`
    四格读数，以及"怎么补"的下一步清单，只有这一份字面量。不拒（或没查成）⇒ `None`。
    """
    if not got.get("refuse"):
        return None
    return fail(str(got.get("reason") or "正文与台账对不上"),
                path=str(rel or ""), kind=str(got.get("kind") or "body_gate"),
                written=False,
                citations=list(got.get("citations") or []),
                missing=list(got.get("missing") or []),
                problems=list(got.get("problems") or []),
                anti_vacuum=str(got.get("anti_vacuum") or ""),
                next_steps=["fs.read(path=\"out/package/MAPPING.json\") 看这一行该填哪格",
                            "doc.build_document（把断言与引用一起重交）",
                            "doc.write_mapping（附录里的记号由它渲染）"])


# ---------------------------------------------------------------- 构造一条断言


def compose_claim(
    text: str,
    *,
    citations: Sequence[str],
    evidence_kind: str,
    section: str,
    is_negative: bool = False,
    negation_kind: str | None = None,
    claim_id: str | None = None,
    kind: str | None = None,
    status: str | None = None,
    proof_location: str | None = None,
    numeric_evidence: Mapping[str, Any] | None = None,
    counterexamples: Sequence[Any] | None = None,
    frozen: bool = False,
    freeze_reason: str = "",
    allowed_use: str | None = None,
    scope_caveat: str = "",
    revision_hash: str = "",
    errata_ids: Sequence[str] | None = None,
) -> dict:
    """构造一条合规的 claim dict。不合规就在这里抛 `ValueError`。
    闸门在这里，但判据只有一份（`claimanatomy`）schema 也会拦（`Document.validate` 有同样的三条硬约束），但它的报错只能说到"claims[3] 没有 citations" —— 而在撰写现场，真正需要被指出来的是"就是这一句话缺引用"。本函数不再自己写任
    何一条检查：它把参数装配成一条 claim，然后交给:func:`agentflow.claimanatomy.validate_claim` 判，把第一个 error 抛出来。这样 G 与 H 的判据不可能漂移（FC-03 / INVENTORY 4.5#10）。强制的规则（全部由 
    `claimanatomy.CLAIM_FIELDS` 声明）- `evidence_kind == "cross_check"` ⇒ 自动填``disclaimer = CROSS_CHECK_DISCLAIMER``。不靠调用方记得写（FC-22）。- 
    `is_negative=True` 且没给 `negation_kind` ⇒ 抛（不静默填默认值）："未证明"、"已证否"、"没搜过"是三件不同的事，默认值等于替作者做了一个他可能不同意的数学判断。-`citations` 为空 ⇒ 抛。无引用的断言在结构上不允许存在（FC-02）。- 
    正文含超过用词上限的措辞 ⇒ 抛（上限由 `wording_ceiling()` 现算：`proof` 永远在，关掉 Lean 时`proof_review` 也在 —— 2026-10-13 更正：这一行此前写的是"而 `evidence_kind != "proof"`"，那是加 
    `proof_review` 之前的旧口径，与代码不符；- `status="作废"`且既无 `errata_ids` 又无 `freeze_reason` ⇒ 抛（作废必须有原因）。- `frozen=True` 且 `freeze_reason` 为空 ⇒ 抛。§8.3 新增的 12 个
    字段（全部可选）`kind` / `status` / `proof_location` / `numeric_evidence` / `counterexamples`/ `frozen`+`freeze_reason` / `allowed_use` / `scope_caveat`
    / `revision_hash`/ `errata_ids` 都是可选参数：不给就不写进 dict（不是写一个假默认值）——"没提这件事"与"明确说了没有"必须能分开（三态纪律）。返回的是磁盘形态（正文字段名是 `text`）：`schema.Document.validate`逐字读 
    `c.get("text")`，而它在 FC-27 禁 AI 区、本任务无权改。判据层的正名是 `statement`，两者的往返由`claimanatomy.migrate_claim` / `to_storage_claim` 一处完成。`claim_id` 可省略：此时按内容派生一个稳
    定代号（同样的内容得到同样的代号）。`build_document` 落库时会按顺序补成 `claim-1…claim-N`。
    """
    cites = [str(c) for c in (citations or [])]
    # 这两条先判：它们要的报错信息里带着断言原文，而 claimanatomy 的
    # 通用报错说不出"就是这一句话"。判据没有第二份 —— 只是更早报同一个缺陷。
    if not cites:
        raise ValueError(
            f"断言「{_one_line(text, 60) or '（空）'}」没有任何 citations："
            "**没有引用的断言不允许进入稿件**（FC-02）——数学断言的价值完全取决于它来自哪里"
        )
    if not str(text or "").strip():
        raise ValueError("断言正文不能为空（一份没有正文的断言不是断言）")
    bad = [c for c in cites if not c.strip()]
    if bad:
        raise ValueError(f"citations 含空元素：{bad!r}（空引用等于没有引用）")

    claim: dict[str, Any] = {
        "claim_id": str(claim_id).strip() if claim_id else _claim_id_of(text, cites),
        "section": str(section or ""),
        "text": str(text),
        "evidence_kind": evidence_kind,
        "citations": cites,
        "is_negative": is_negative is True,
        "negation_kind": negation_kind,
        #: cross_check / proof_review 的那句声明由结构强制，不靠人记得写（FC-22）。
        "disclaimer": _disclaimer_for(evidence_kind),
    }
    #: §8.3 的字段：给了才写（不给就不写键 —— 见 docstring 的三态理由）。
    extra = {
        "kind": kind,
        "status": status,
        "proof_location": proof_location,
        "numeric_evidence": dict(numeric_evidence) if numeric_evidence is not None else None,
        "counterexamples": list(counterexamples) if counterexamples is not None else None,
        "allowed_use": allowed_use,
        "scope_caveat": scope_caveat,
        "revision_hash": revision_hash,
        "errata_ids": list(errata_ids) if errata_ids is not None else None,
        "freeze_reason": freeze_reason,
    }
    for key, val in extra.items():
        if val is None:
            continue
        if key == "freeze_reason" and not str(val).strip():
            continue
        claim[key] = val

    # ---- EE-06 的产出方那一半（`status` / `allowed_use`）：只在该字段真有依据时写。
    #
    # 依据不是这里新造的判据，是 `claimanatomy` 早就写死的两条一致性规则：
    #   * `evidence_kind="proof"` ⇒ `status="证"`（"`status=证` + `evidence_kind != proof`
    #     ⇒ 不一致"，FC-22）；
    #   * `evidence_kind="cross_check"` ⇒ `status="验"` + `allowed_use="Remark only"`
    #     （"只有数值支撑的结论不得出现在摘要/主结果，必须降为 Remark"）；
    #   * 其余（`heuristic` 或空）⇒ 一个都不写 —— 没有依据就是没有依据。
    # 三态：正解是"有依据的写、没依据的不写"，不是"给每条补一个默认值"—— 后者会把"从没
    # 问过"伪造成"待精化"（`draft/archive-SCHEMA-MIGRATION-PROPOSAL-claims.md`（已退役）§3.2）。调用方显式
    # 给了就以调用方为准（上面那个循环已经写进去了，这里不覆盖）。
    if status is None and evidence_kind == "proof":
        claim["status"] = "证"
    elif status is None and evidence_kind == "cross_check":
        claim["status"] = "验"
    if allowed_use is None and evidence_kind == "cross_check":
        claim["allowed_use"] = "Remark only"
    if frozen is True:
        claim["frozen"] = True

    # ---- 唯一的判据来源：claimanatomy。第一个 error 即抛（带断言原文）。
    #
    # 报错里必须带族号 + 该族正例（`draft/39` §3.11 四 D10，用户 2026-10-05 裁）：
    # 旧形态只说"断言不合规：<message>"，模型下一步只能猜该改什么 —— 而 §3.8 的 8 族
    # 本来就是判据的骨架，族号与正例是现成的（`claimanatomy.family_note`，一处派生）。
    check = CA.validate_claim(claim)
    errors = [i for i in check.issues if i.level == "error"]
    if errors:
        by_family = "；".join(f"{i.message} ⇒ {CA.family_note(i.code)}" for i in errors)
        raise ValueError(
            f"断言「{_one_line(text, 60)}」不合规：{by_family}"
            f"（判据出处：claimanatomy.CLAIM_FIELDS；issue code={[i.code for i in errors]}；"
            f"族号={[i.family for i in errors]}）"
        )
    # 自检一次：构造函数若产出了自己都过不了的断言，那是本函数的 bug，不是调用方的。
    if not check.checked:  # pragma: no cover - 判据层崩了才会到这里
        raise AssertionError(f"claimanatomy 检查器自身异常：{check.undecided_reason}")
    return claim


# ---------------------------------------------------------------- 渲染


def render_markdown(
    doc: Mapping[str, Any],
    *,
    dependencies: Sequence[Mapping[str, Any]] | None = None,
) -> str:
    """把稿件渲染成人可读的 markdown（中文、表格优先、每条断言带代号）。
    风格沿用 `agent_d.write_report`：中文、表格优先、每条结论带代号。
    ====================================  ==========================================表
    对应约束====================================  ==========================================证据档位统计（proof / cross_check /      FC-10：
    三档分开计数，禁止单一通过率 heuristic）否定型结论分类（未证明/已证否/未搜索）   FC-25：四种否定分开计数依赖表（带 external_unavailable 标注）
    FC-23：引用的外部结论必须显式可见断言清单（每条带 citations）            FC-02：每条断言都能回答"我引用谁
    "====================================  ==========================================
    三态纪律：`dependencies=None` 表示调用方没给依赖清单（没查），此时表里写"未提供"，而不是写"0 条" —— "没查"和"查了、没有"必须能分开。
    ## 渲染层门（`draft/17` §8.4 的 G14 降级合规门在这里落地）
    `status="作废"` 的断言 —— 以及 `allowed_use="移入 open"` 的断言 ——不得出现在正文主结果区（§3 断言清单）。它们被移到附录 A，并必须带上撤销原因（`errata_ids`
    或 `freeze_reason`）。判据只有一份：`claimanatomy.main_body_claims()` / `retracted_claims()`。
    """
    all_claims = [c for c in (doc.get("claims") or []) if isinstance(c, Mapping)]
    # G14 的渲染层落地：正文主结果区只放未被撤销、且未被降级为 open 的断言。
    claims = list(CA.main_body_claims(all_claims))
    retracted = list(CA.retracted_claims(all_claims))
    downgraded_open = [
        c for c in all_claims
        if isinstance(c, Mapping) and c.get("allowed_use") == "移入 open" and not CA.is_retracted(c)
    ]
    doc_id = str(doc.get("doc_id") or "?")
    deps_checked = dependencies is not None
    deps = list(dependencies or [])

    lines: list[str] = []
    lines.append(f"# {doc.get('title') or '（无标题）'}")
    lines.append("")
    lines.append(
        f"- 稿件代号：`doc:{doc_id}`；类型：`{doc.get('kind')}`；"
        f"状态：`{doc.get('status')}`；审校轮次：{doc.get('review_rounds', 0)}"
    )
    lines.append(
        f"- 断言数：{len(all_claims)}（正文主结果区 {len(claims)}、"
        f"**已作废 {len(retracted)}（在附录 A，不在正文）**、"
        f"移入 open {len(downgraded_open)}）；"
        f"依赖数：{len(deps) if deps_checked else '未提供（没查）'}"
    )
    if doc.get("markdown_path"):
        lines.append(f"- 本文件：`{doc['markdown_path']}`")
    lines.append("")

    # ---- 0. 阅读须知
    lines.append("## 0. 阅读须知")
    lines.append("")
    lines.append("1. **每条断言都带引用**（`citations`，形如 "
                 + citation_prefix_examples() + "）。")
    lines.append("   没有引用的断言在结构上无法进入本稿（`schema.Document.validate` 强制）。")
    # 证据档位那一段从词表现算（2026-10-13 修）：此前这里写死"只有三档"并列了
    # 三档（`proof` / `cross_check` / `heuristic`），而下面第 1 节的表按
    # `S.EVIDENCE_KINDS` 逐档出行 —— `proof_review` 加进来之后，同一篇稿子的第 0 节
    # 说"三档"、第 1 节的表却列出四行，自相矛盾。真机读数：
    # `projects/p6t2-research-20261012b/documents/0002.md`（无 Lean 模式那一趟）第 11 行
    # 逐字是"只有三档"，而第 19–24 行的表里赫然有 `proof_review` 一行。
    # 后果不只是难看：没有 Lean 的用户读到这句话，会以为"逐行审阅过的证明"这一档
    # 不存在 —— 而那一档正是他这个模式下唯一能承载"定理 / 证明"的凭据。
    _levels = "、".join(f"`{k}`（{EVIDENCE_LABELS.get(k, '')}）" for k in S.EVIDENCE_KINDS)
    lines.append(f"2. 证据档位共 {len(S.EVIDENCE_KINDS)} 档，且**必须分列**：{_levels}。")
    lines.append(f"3. **`cross_check` 不是证明**：这类断言后面自动附「{CROSS_CHECK_DISCLAIMER}」；")
    _pr = DISCLAIMER_BY_EVIDENCE_KIND.get("proof_review", "")
    if _pr and "proof_review" in S.EVIDENCE_KINDS:
        lines.append(f"   `proof_review` 那一档同样自带「{_pr}」—— 两条声明各写在自己那一栏里。")
    lines.append("4. 否定型结论分四类：未证明 / 已证否 / 未搜索 / 无本地证据 —— 它们的含义完全不同，")
    lines.append("   合并计数会让人把「没搜过」读成「已证否」。")
    lines.append("")

    # ---- 1. 证据档位统计（FC-10）
    ek_count: dict[str, int] = {k: 0 for k in S.EVIDENCE_KINDS}
    unknown_ek = 0
    for c in claims:
        ek = str(c.get("evidence_kind") or "")
        if ek in ek_count:
            ek_count[ek] += 1
        else:
            unknown_ek += 1
    lines.append("## 1. 证据档位统计（分档计数，不是单一通过率）")
    lines.append("")
    lines.append("| 证据档位 | 含义 | 条数 |")
    lines.append("|---|---|---|")
    for k in S.EVIDENCE_KINDS:
        lines.append(f"| `{k}` | {EVIDENCE_LABELS.get(k, '')} | {ek_count[k]} |")
    if unknown_ek:
        lines.append(f"| （非法档位） | 不在 {S.EVIDENCE_KINDS} 里的取值 | {unknown_ek} |")
    lines.append("")
    lines.append(
        "说明：一个「通过率 80%」会掩盖「另外 20% 是失败还是没校验」这个决定性差异，"
        f"因此这里**只报分档计数**（FC-10）：每一档一条，档数由 `schema.EVIDENCE_KINDS` 定，"
        f"今天是 {len(S.EVIDENCE_KINDS)} 档。"
    )
    lines.append("")

    # ---- 2. 否定型结论分类（FC-25）
    neg_count: dict[str, int] = {k: 0 for k in S.NEGATION_KINDS}
    neg_unclassified = 0
    positive = 0
    for c in claims:
        if c.get("is_negative") is True:
            nk = str(c.get("negation_kind") or "")
            if nk in neg_count:
                neg_count[nk] += 1
            else:
                neg_unclassified += 1
        else:
            positive += 1
    lines.append("## 2. 否定型结论分类（未证明 / 已证否 / 未搜索 必须分开）")
    lines.append("")
    lines.append("| 分类 | 含义 | 条数 |")
    lines.append("|---|---|---|")
    for k in S.NEGATION_KINDS:
        lines.append(f"| `{k}`（{NEGATION_LABELS.get(k, '')}） | 见 schema.NEGATION_KINDS | {neg_count[k]} |")
    if neg_unclassified:
        lines.append(f"| （未分类） | 否定型却没有合法 `negation_kind` —— **违规** | {neg_unclassified} |")
    lines.append(f"| （非否定型断言） | 本表不计入 | {positive} |")
    lines.append("")
    lines.append(
        "说明：「未证明」与「已证否」在数学上有天壤之别；检索上「库里没有」与「这世上没有」也是两件事（FC-25）。"
    )
    lines.append("")

    # ---- 3. 断言清单
    lines.append("## 3. 断言清单（每条带引用）")
    lines.append("")
    by_section: dict[str, list[Mapping[str, Any]]] = {}
    for c in claims:
        by_section.setdefault(str(c.get("section") or "（未分节）"), []).append(c)
    for i, (sec, group) in enumerate(by_section.items(), 1):
        lines.append(f"### 3.{i} {sec}")
        lines.append("")
        for c in group:
            cid = str(c.get("claim_id") or "?")
            ek = str(c.get("evidence_kind") or "")
            cites = [str(x) for x in (c.get("citations") or [])]
            lines.append(f"**`{cid}`**｜证据档位 `{ek}`｜引用：{('、'.join(f'`{x}`' for x in cites)) or '**（无引用 —— 违规）**'}")
            lines.append("")
            # ---- §8.3 的生命周期字段（有才显示；没有就不写，见三态纪律）
            meta: list[str] = []
            if c.get("kind"):
                meta.append(f"类型 `{c.get('kind')}`")
            if c.get("status"):
                meta.append(f"生命周期 `{c.get('status')}`")
            if c.get("allowed_use"):
                meta.append(f"可用范围 `{c.get('allowed_use')}`")
            if c.get("proof_location"):
                meta.append(f"证明位置 `{c.get('proof_location')}`")
            if c.get("revision_hash"):
                meta.append(f"版本 hash `{c.get('revision_hash')}`")
            if c.get("frozen") is True:
                meta.append(f"已冻结（理由：{_one_line(c.get('freeze_reason'), 60) or '**未登记 —— 违规**'}）")
            if meta:
                lines.append("- " + "；".join(meta))
                lines.append("")
            if c.get("scope_caveat"):
                lines.append(f"- **适用范围限定**：{_one_line(c.get('scope_caveat'), 160)}")
                lines.append("")
            ne = c.get("numeric_evidence")
            if isinstance(ne, Mapping):
                lines.append(
                    "- 数值证据：`script={}`、`range={}`、`n_cases={}`、`n_counterexamples={}`".format(
                        ne.get("script"), ne.get("range"), ne.get("n_cases"), ne.get("n_counterexamples")
                    )
                )
                lines.append("")
            if c.get("counterexamples"):
                lines.append(
                    f"- **反例 {len(list(c['counterexamples']))} 条**："
                    + "、".join(_one_line(x, 60) for x in list(c["counterexamples"])[:5])
                )
                lines.append("")
            if c.get("errata_ids"):
                lines.append("- 相关勘误：" + "、".join(f"`{x}`" for x in list(c["errata_ids"])))
                lines.append("")
            lines.append(CA.claim_statement(c))
            lines.append("")
            if ek == "cross_check":
                d = str(c.get("disclaimer") or "").strip()
                lines.append(
                    f"> ⚠️ {d or '（缺 disclaimer —— 违规：cross_check 必须声明「' + CROSS_CHECK_DISCLAIMER + '」）'}"
                )
                lines.append("")
            if c.get("is_negative") is True:
                nk = str(c.get("negation_kind") or "")
                lines.append(f"- 否定分类：`{nk}`（{NEGATION_LABELS.get(nk, '未分类/非法')}）")
                lines.append("")
    if not claims:
        lines.append("（本稿没有任何断言 —— 那它不是一份稿件。）")
        lines.append("")

    # ---- 4. 依赖（FC-23）
    lines.append("## 4. 依赖（FC-23：引用的外部结论必须显式标记）")
    lines.append("")
    if not deps_checked:
        lines.append(
            "> 依赖清单**未提供**（本次渲染没有查依赖）—— 这**不等于**「依赖都闭合」。"
        )
        lines.append("")
    else:
        lines.append("| 依赖代号 | kind | 标签 | 状态 | 来源 | 页码范围 | 未闭合原因 |")
        lines.append("|---|---|---|---|---|---|---|")
        if not deps:
            lines.append("| - | - | （本稿当前登记的依赖：**0 条**） | - | - | - | - |")
        for d in deps:
            st = str(d.get("status") or "")
            src = d.get("source_lit_id") or d.get("source_experiment_id") or "-"
            pr = d.get("page_range") or {}
            pr_label = pr.get("label") or (
                f"pp. {pr.get('start')}-{pr.get('end')}" if pr.get("start") else "-"
            )
            mark = "⚠️ **外部不可得**" if st == "external_unavailable" else ("❗悬空" if st == "dangling" else "")
            lines.append(
                f"| `dep:{d.get('dep_id')}` | {d.get('kind')} | {_one_line(d.get('label'), 60)} | "
                f"`{st}`{(' ' + mark) if mark else ''} | {src} | {pr_label} | "
                f"{_one_line(d.get('status_reason'), 80) or '-'} |"
            )
        lines.append("")
        ext = [d for d in deps if str(d.get("status")) == "external_unavailable"]
        dang = [d for d in deps if str(d.get("status")) == "dangling"]
        if ext:
            lines.append(
                f"> ⚠️ **本稿有 {len(ext)} 条依赖引用了本项目拿不到的来源**（表中带「外部不可得」者）："
                + "、".join(f"`dep:{d.get('dep_id')}`（{_one_line(d.get('label'), 40)}）" for d in ext)
            )
            lines.append("> ")
            lines.append(
                "> 这些前提**没有被本项目独立验证**：结论的适用范围必须按「假设」读，"
                "而不是按「已证事实」读（FC-23 的真实案例：论文里 `companion book [6, Thm 6.5]` 给出 "
                "Spec S̃_m = [−m, m]，而那本书不在本项目可得范围内）。"
            )
            lines.append("")
        if dang:
            lines.append(
                f"> ❗ 本稿还有 {len(dang)} 条依赖**悬空**（既没闭合、也没说明为什么拿不到）："
                + "、".join(f"`dep:{d.get('dep_id')}`" for d in dang)
            )
            lines.append("")

    # ---- 5. 未解决的问题
    lines.append("## 5. 未解决的问题")
    lines.append("")
    probs = [str(x) for x in (doc.get("open_problems") or [])]
    if probs:
        for p in probs:
            lines.append(f"- {p}")
    else:
        lines.append("（无）—— 注意：这只表示本稿没有登记开放问题，不表示所有问题都已解决。")
    lines.append("")

    # ---- 附录 A：已作废的断言（G14：它们不得出现在正文主结果区）
    #
    # 为什么正文里要显式承认有多少条被移出去了：只把作废断言删掉，
    # 读者会把"作者改过主意"这件事读成"这些结论从来没存在过"。
    # 参考体例里 `作废` 是常规状态，它的价值恰恰在于"看得见"。
    lines.append("## 附录 A. 已作废的断言（不在正文主结果区）")
    lines.append("")
    if not retracted and not downgraded_open:
        lines.append("（无。本稿没有 `status='作废'` 的断言。）")
        lines.append("")
    if retracted:
        lines.append(
            f"> ⚠️ 本稿有 **{len(retracted)} 条断言已作废**（`status='作废'`）。"
            "它们被**排除在正文主结果区之外**（`claimanatomy.main_body_claims`），"
            "并在此逐条留痕 —— 一条已撤销的断言被当成有效结论引用，是本项目最不愿看到的失效形态。"
        )
        lines.append("")
        lines.append("| 断言 | 撤销原因 | 原文（截断） |")
        lines.append("|---|---|---|")
        for c in retracted:
            cid = str(c.get("claim_id") or "?")
            reason = CA._retraction_reason(c) or "**（未登记原因 —— 违规）**"
            lines.append(
                f"| `{cid}` | {_one_line(reason, 80)} | {_one_line(CA.claim_statement(c), 120)} |"
            )
        lines.append("")
    for c in downgraded_open:
        lines.append(
            f"- `{c.get('claim_id')}` 被降级为 `allowed_use='移入 open'`："
            f"{_one_line(CA.claim_statement(c), 100)}（它属于开放问题，不属于本文的结论）"
        )
    if downgraded_open:
        lines.append("")

    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- 中间产物自己的 sha（`D-44`）
#
# 业主 2026-10-24：「只对论文负责是正确的，documents等都是中间产物」＋
# 「H 审论文（out/package/main.tex / pdf），documents 只是它的登记行」。
#
# 于是 `documents` 这一行是中间产物，它指向的 markdown 只是 `render_markdown` 的一份呈现。
# 这一节记的是"写这一行时盘上那份 markdown 的字节 sha256"：
#   * 唯一口径 = `artifacts.sha256_of`（字节级，不做任何归一化）。不接收调用方传进来的值，
#     也不在别处再算一份 —— sha 一旦有两个来源，"这一份有没有变过"就没有答案了；
#   * 落点是事件流里的一条 info（`Tx.info`），不是那一行上的新字段：`documents` 的字段面
#     归 `schema.py`（FC-27 禁改区）；而它现有的 `content_sha256` 是"这一版内容"的规范哈希
#     （签名台账与 `doc:@hash` 内部引用都钉它）—— 把文件 sha 塞进那一格会让 `verify` 的
#     重算判据与整条签名链同时失效（改写侧每写一次文件就换一次字节，而内容一个字节没变）；
#   * 只用于人工追溯「这份中间产物后来有没有被人改过」，不作任何收工门的判据（读侧
#     `document_artifact_readings` 的结论没有进 `verify`、也没有进 `closing`）。
#
# 为什么"文件字节"不等于"内容哈希"：`render_markdown` 会把 `status` / 审校轮次画进文件，
# 而 H 审完只改 `status` ⇒ 同一份内容、状态一翻，盘上那份文件的 sha 就变了；`Path.write_text`
# 在 Windows 上还会把 "\n" 翻成 "\r\n" ⇒ 同一份内容在两个平台上也是两个字节串。所以文件的
# sha 只能是"这一份产物"的指纹，不能是"这一版内容"的指纹。

#: 事件流里记"这条中间产物的 sha"的 message（读侧按它反查）。
ARTIFACT_EVENT = "documents.markdown_sha256"

#: 「这一行的正文以哪份文件为准」的唯一口径（甲，2026-11-11）。
#:
#: 业主口径（`draft` 与本批施工单）：H 审的是论文正文 `out/package/main.tex`，
#: `documents` 只是它的登记行。所以 kind="paper" 的行，正文 = `out/package/main.tex`；
#: 其它 kind（note / survey）没有 tex，正文就是它自己的
#: `markdown_path` 那份渲染产物。
#:
#: 为什么记的是"文件字节的 sha"而不是 `content_sha256`：后者是这一版「内容」的规范
#: 哈希（`signatures.content_sha256_of`，签名台账与 `doc:@hash` 都钉它），
#: 把文件 sha 塞进去会让 `verify.content_hash_mismatch` 与整条签名链同时失效
#: （D-44 的现场，见上一节）。文件 sha 继续走「同一条」 `ARTIFACT_EVENT` 读数，
#: 不新造第二份账。
BODY_TEX_REL = "out/package/main.tex"


def body_artifact_of(root: Any, doc: Mapping[str, Any]) -> tuple[str, Path | None]:
    """这一行的「正文」是哪个文件 ⇒ `(工作区相对路径, 绝对路径或 None)`。

    口径见 :data:`BODY_TEX_REL`：paper ⇒ `out/package/main.tex`（即使它还没落盘，
    也返回这个落点 —— "正文还不在盘上"本身必须是一条可读的读数，不能退回
    markdown 冒充正文）；其它 kind ⇒ 自己的 `markdown_path`。
    """
    kind = str(doc.get("kind") or "")
    rel = BODY_TEX_REL if kind == "paper" else str(doc.get("markdown_path") or "")
    rel = rel.replace("\\", "/")
    if not rel:
        return "", None
    return rel, Path(str(root)) / rel


def note_markdown_artifact(store: Any, doc_id: Any, rel: Any, absolute: Any, *,
                           actor: str = "agent-G") -> dict:
    """给"已经写好的一份中间产物"补记一条 sha（自己开一笔只记日志的事务）。

    它是给"重画 markdown"那条路用的（`AgentG.refresh_markdown`：依赖是稿件写完之后
    才登记的，重画是正常动作）。为什么不把 `store.tx` 写进那个调用方：那条路的职责是
    只重画文件、不改任何数据行，而"写 documents 行的事务必须跑 normalize_claims"
    这条机械判据（`tests/test_core_audit_efgh.py`）会把它读成一次写稿 —— 在这里开事务
    就把两件事分清了：这里只追加一条 info 事件，一个字段都不写。

    `body` 由调用方按 :func:`body_artifact_of` 算好传进来（甲）：正文那一份可能是
    `out/package/main.tex`（paper），也可能就是 rel 自己（其它 kind）。
    """
    doc = next((dict(r) for r in store.rows("documents")
                if str(r.get("doc_id")) == str(doc_id)), None)
    body_rel, body_abs = body_artifact_of(getattr(store, "root", ""), doc or {})
    with store.tx("documents", actor=actor, note=f"{ARTIFACT_EVENT} doc:{doc_id}") as tx:
        return record_markdown_artifact(tx, doc_id, rel, absolute,
                                        body_rel=body_rel, body_absolute=body_abs)


def record_markdown_artifact(tx: Any, doc_id: Any, rel: Any, absolute: Any,
                             *, body_rel: Any = None,
                             body_absolute: Any = None) -> dict:
    """在那笔写 `documents` 行的事务里，记下盘上那份 markdown 的字节 sha256。

    必须在文件写完之后调（`D-44` 的现场就是"记的 sha 与盘上那份对不上"）。
    读不到文件时不编一个哈希：`sha256` 留空 + `problem` 写清原因 ——
    "我没读到"与"我读到了、就这么长"必须分得开（三态纪律）。

    ## 甲（2026-11-11）：正文那一份的 sha 同一条事件里记
    `body_rel` / `body_absolute` 是"这一行的正文以哪份文件为准"的落点
    （:func:`body_artifact_of`）。paper 行的正文是 `out/package/main.tex`，
    不是这份 `render_markdown` 产物；两份的 sha 各占一格，互不冒充。
    文件还没落盘时 `body_sha256` 留空 + `body_problem` 说清 ——
    "正文还不在盘上"是一条「读数」，不许退回 markdown 冒充它。

    返回的读数与事件里的字段逐字相同，方便调用方把它带进自己的返回值。
    """
    from .. import artifacts as A

    def _probe(p: Any) -> tuple[str, int, str]:
        if p is None:
            return "", 0, "没有正文落点"
        path = Path(str(p))
        try:
            return A.sha256_of(path), int(path.stat().st_size), ""
        except OSError as e:  # noqa: BLE001 —— 读不到是读数，不是异常上抛
            return "", 0, f"{type(e).__name__}: {e}"

    sha256, size, problem = _probe(absolute)
    body_path = str(body_rel or "").replace("\\", "/")
    body_sha256, body_bytes, body_problem = _probe(body_absolute)
    reading = {
        "doc_id": str(doc_id),
        "path": str(rel or "").replace("\\", "/"),
        "sha256": sha256,
        "bytes": size,
        "problem": problem,
        "body_path": body_path,
        "body_sha256": body_sha256,
        "body_bytes": body_bytes,
        "body_problem": body_problem,
    }
    tx.info(ARTIFACT_EVENT, **reading, note=(
        "中间产物（documents 行指向的 markdown）与「正文」（paper 行 = "
        "`out/package/main.tex`；其它 kind = markdown 自己）写盘那一刻的字节 sha256；"
        "只作人工追溯，不作任何收工门判据"
    ))
    return reading


#: `documents` 渲染产物在产物台账里的类别前缀（`document-paper` / `document-note` / …）。
#:
#: 为什么不直接写 `documents.kind`：`note` 这一档在台账里还会被"草稿本"
#: （`notes/<角色>.md`）用；两件事共用一个 kind，读台账的人就分不清"这是稿件"
#: 还是"某人的便签"。前缀只说一件事：这份产物是 `documents` 那一行指向的 markdown。
DOCUMENT_ARTIFACT_KIND_PREFIX = "document-"


def register_markdown_artifact(root: Any, *, rel: Any, doc_kind: Any,
                               producer: Any, task_id: Any = "",
                               note: Any = "", store: Any = None,
                               role: str = "", instance_code: str = "",
                               identity_conflict: str = "") -> tuple[dict, str]:
    """把刚渲染到盘上的那份 `documents` markdown 登进产物台账（`ARTIFACTS.jsonl`）。

    它补的是 `D-44` 那条读数的另一半：`record_markdown_artifact` 只把 sha 记进
    事件流（`documents` 行上的那一格），而"这个路径归谁产"此前没有任何地方
    回答 —— 于是真机上 `documents/` 下的稿件在产物台账里全部是 `unowned`。

    sha256 由 `artifacts.record` 从写盘后的字节现算（不接收传进来的值，也不
    在别处再算一份）：与 `record_markdown_artifact` 记进事件流的那一格同一个口径、
    同一个文件 —— 两处对不上时，说明这两份读数看的不是同一份字节。

    `producer` 归一到角色面（`agent-G` ⇒ `G`）：台账那一格回答"哪个角色产的"，
    实例名/装配前缀不该出现在那里（否则 `summarize()["unregistered"]` 会把
    框架自己的角色读成"没登记的外部生产者"）。
    """
    from .. import artifacts as A

    name = str(producer or "").strip()
    if name.startswith("agent-"):
        name = name[len("agent-"):]
    entry, problem = A.record_or_problem(
        root, path=rel, producer=name or "G",
        kind=f"{DOCUMENT_ARTIFACT_KIND_PREFIX}{doc_kind or 'note'}",
        task_id=str(task_id or ""), role=str(role or ""),
        instance_code=str(instance_code or ""),
        identity_conflict=str(identity_conflict or ""),
        store=store,
        note=str(note or "documents 行指向的 markdown（由 doc_tools 渲染）"),
    )
    return entry, problem


#: `document_artifact_readings` 每行的状态（四态 + 第三态"没记过"）。
ARTIFACT_STATUSES: tuple[str, ...] = ("ok", "changed", "missing", "unreadable", "unrecorded")


def document_artifact_readings(store: Any, doc_ids: Sequence[str] | None = None) -> dict:
    """逐行报：`documents` 行指向的那份中间产物，现在还是不是写它时那一份。

    `status` 取 :data:`ARTIFACT_STATUSES` 之一：

    - `ok`：盘上那份与写这一行时逐字节相同；
    - `changed`：文件还在，但字节变了（只作读数：`refresh_markdown` / `revise`
      正常改写它也是这一档）；
    - `missing` / `unreadable`：不在了 / 读不出来（两种处置不同，不折平）；
    - `unrecorded`：这条行没被记过 sha（改动之前写的行都是这一档）——
      那是"判不了"，不是"没问题"。

    为什么它不是判据：业主对这条的全部口径是"只用于人工追溯，不作收工门判据"。
    所以本函数不做通过/不通过，只给四态读数；任何门都不许拿它当收工条件。
    """
    from .. import artifacts as A

    want = {str(x) for x in doc_ids} if doc_ids is not None else None
    recorded: dict[str, dict] = {}
    for e in store.read_events():
        if str(e.get("op") or "") != "info":
            continue
        if str(e.get("message") or "") != ARTIFACT_EVENT:
            continue
        did = str(e.get("doc_id") or "")
        if not did:
            continue
        # 最后一次写入为准：同一份稿件可以改很多次（revise / refresh_markdown）
        recorded[did] = dict(e)
    root = Path(str(getattr(store, "root", "") or "."))

    def _state(target_rel: str, recorded_sha: str) -> tuple[str, str, int, str]:
        """`(status, sha_now, bytes_now, reason)` —— 与 markdown 那一份同一套四态。"""
        if not target_rel:
            return "missing", "", 0, "这一行没有落点可核对"
        target = root / target_rel
        if not target.is_file():
            return "missing", "", 0, f"{target_rel} 不在盘上了"
        try:
            sha_now = A.sha256_of(target)
            size_now = int(target.stat().st_size)
        except OSError as e:  # noqa: BLE001 —— 读不出来是第三态，不是"没变"
            return "unreadable", "", 0, f"{target_rel} 读不出来（{type(e).__name__}: {e}）"
        if not recorded_sha:
            # 写那一行时这份文件还没落盘（甲：正文可能晚于 documents 行才写）——
            # 现在盘上有了 ⇒ "变了"是唯一诚实的读数，不许写 ok。
            return "changed", sha_now, size_now, (
                f"写这一行时 {target_rel} 还不在盘上（记录的 sha 为空），"
                f"它现在有了（{sha_now[:16]}…）⇒ 正文在这一行之后被写过"
            )
        if sha_now == recorded_sha:
            return "ok", sha_now, size_now, ""
        return "changed", sha_now, size_now, (
            f"中间产物内容已变：{target_rel} 写这一行时是 {recorded_sha[:16]}…，"
            f"盘上现在是 {sha_now[:16]}…（只作读数，不进任何门）"
        )

    rows: list[dict] = []
    for doc in store.rows("documents"):
        did = str(doc.get("doc_id") or "")
        if want is not None and did not in want:
            continue
        rel = str(doc.get("markdown_path") or "")
        got = recorded.get(did)
        body_rel, _body_abs = body_artifact_of(root, doc)
        body_recorded = str((got or {}).get("body_sha256") or "")
        body_status, body_now, body_bytes, body_reason = _state(body_rel, body_recorded)
        markdown_status, sha_now, bytes_now, reason = _state(
            rel, str((got or {}).get("sha256") or ""))
        row = {
            "doc_id": did,
            "markdown_path": rel,
            "sha256_recorded": str((got or {}).get("sha256") or ""),
            "sha256_now": sha_now,
            "bytes_now": bytes_now,
            "status": markdown_status if got is not None else "unrecorded",
            "reason": (
                "这一行没有被记过中间产物的 sha（改动之前写的行）⇒ 判不了它有没有变过"
                if got is None else reason
            ),
            # ---- 甲：正文那一份（paper = `out/package/main.tex`，其它 kind = markdown）
            "body_path": body_rel,
            "body_sha256_recorded": body_recorded,
            "body_sha256_now": body_now,
            "body_bytes_now": body_bytes,
            "body_status": body_status if got is not None else "unrecorded",
            "body_reason": (
                "这一行没有被记过正文的 sha（改动之前写的行）⇒ 判不了它有没有变过"
                if got is None else body_reason
            ),
        }
        rows.append(row)
    # 出口自检：状态词表只有一个声明面（ARTIFACT_STATUSES），实现不许漏出一个新词。
    unknown_status = sorted({str(r["status"]) for r in rows} - set(ARTIFACT_STATUSES))
    if unknown_status:
        raise ValueError(f"中间产物读数的状态 {unknown_status} 不在 {ARTIFACT_STATUSES} 里")
    changed = [r["doc_id"] for r in rows if r["status"] == "changed"]
    return {
        # 三态：一条都没记过 ⇒ 这一维"没查成"（不是"都好好的"）
        "checked": bool(recorded),
        "reason": (
            f"核对了 {len(rows)} 行；内容已变 {len(changed)} 行"
            + (f"（{changed[:5]}）" if changed else "")
            if recorded
            else "没有任何一行被记过中间产物的 sha ⇒ 这一维**没查成**（不是'没变过'）"
        ),
        "rows": rows,
    }


# ---------------------------------------------------------------- 落库


def normalize_claims(claims: Sequence[Mapping[str, Any]]) -> list[dict]:
    """补齐/规范化断言，并用 `scan_claim` 逐条把关。有任何 error 级发现即抛。

    这里刻意不自动补 disclaimer（虽然 `compose_claim` 会补）：
    构造函数负责"帮作者构造出合规的断言"，落库闸门负责"拒绝不合规的断言"。
    让闸门顺手把违规项改好，会让"调用方漏写了声明"这件事从此不可见 ——
    那正是本框架最忌讳的静默修复。
    """
    if not claims:
        raise ValueError("claims 不能为空 —— 一份没有任何断言的稿件不是稿件")
    out: list[dict] = []
    seen: set[str] = set()
    # ---- `claim_id` 由脚本分配（`draft/39` §3.11 四 D10，用户 2026-10-05 裁）
    #
    # 为什么把模型写的那一个丢掉：第 8 族（同一稿件里代号重复）本该是判据，
    # 但它可以退化成"根本不可能发生"—— 只要代号不由模型发。语料里已经出现过
    # 重复代号的形态（同一次生成里两条断言都叫 `claim-2`），而"重复代号"的后果是
    # 审校定位失效（`proof_location` 指向两条里的一条，没人知道哪条）。
    # 丢掉不等于丢弃信息：模型自写的代号被当作别名，本文档内对它的引用
    # （`proof_location="claim-3:12"`）按别名表改写成本脚本分配的代号。
    # 别名不落进行里（它是"被丢掉的那个"）：落进去会变成 claimanatomy 的
    # `undeclared_field`（未声明字段），而那是第 1 族的告警 —— 一条本该干净的稿件
    # 会因为"我们记下了自己丢掉的东西"而多出一堆 warning。
    supplied_to_allocated: dict[str, str] = {}
    for i, c in enumerate(claims, 1):
        if isinstance(c, Mapping):
            given = str(c.get("claim_id") or "").strip()
            if given:
                supplied_to_allocated.setdefault(given, f"claim-{i}")
    for i, c in enumerate(claims, 1):
        if not isinstance(c, Mapping):
            raise ValueError(f"claims[{i}] 必须是对象，收到 {type(c).__name__}")
        row = dict(c)
        cid = f"claim-{i}"
        row["claim_id"] = cid
        # 本文档内的自指（`proof_location="claim-3:12"`）按别名表改写：
        # 不改写的话，"代号由脚本发"会把模型自己写的引用全部打断（那是把一条判据
        # 换成另一种坏法，而不是消除坏法）。
        loc = str(row.get("proof_location") or "").strip()
        if loc:
            base, _, rest = loc.partition(":")
            if base in supplied_to_allocated:
                row["proof_location"] = (supplied_to_allocated[base]
                                         + (f":{rest}" if rest else ""))
        row["section"] = str(row.get("section") or "")
        row["is_negative"] = row.get("is_negative") is True
        row.setdefault("negation_kind", None)
        # 正文字段名归一：判据层的正名是 `statement`，磁盘形态是 `text`
        # （`schema.Document.validate` 读 `text`，而它在禁 AI 区）。
        # 这一处转换是全项目唯一的迁移点（`claimanatomy.migrate_claim`）。
        row["text"] = CA.claim_statement(row)
        row["citations"] = [str(x) for x in (row.get("citations") or [])]
        if cid in seen:
            raise ValueError(f"claims 出现重复 claim_id：{cid}（重复代号会让审校无法定位）")
        seen.add(cid)
        check = scan_claim(row)
        if check["error_count"]:
            # 逐条带上族号 + 该族正例（`draft/39` §3.11 四 D10）：这条路才是落库现场
            # 真正会撞上的那道门（`build_document` → 这里），而被拒的写作者需要的是
            # "改哪一栏、照什么写"，不是一句"未通过机械检查"。
            detail = "；".join(
                f"{f['message']} ⇒ {CA.family_note(f.get('code') or '')}"
                for f in check["findings"] if f["level"] == "error")
            families = [f.get("family") for f in check["findings"] if f["level"] == "error"]
            # 报错里必须带断言原文：只说 `claims[3] 不合规`，人还得回去数第 3 条是哪条。
            # 原文放前面（"就是这句话出的问题"才是现场最需要的信息）。
            raise ValueError(
                f"断言原文：「{_one_line(row['text'], 80)}」"
                f"（claims[{i}]／{cid}）未通过机械检查：{detail}（族号={families}）"
            )
        out.append(row)
    return out


def _document_owner(store: Any, actor: Any) -> dict:
    """稿件行的归属读数（K11，2026-11-19）：写这一行的是哪一趟、哪个 G 实例。

    `identity.resolve_identity` 是实例身份的唯一来源（名册名 > 召唤标签 >
    `tasks.instance` > 台账号）；`owner_task` / `owner_instance` 与 `created_by`
    分开：`created_by` 是 actor（可能只剩角色桶 `agent-G`），那两格是「这一支笔」——
    读侧与删除都按它判，判据在 `rowscope`。

    GD-01（2026-11-19）：`created_by` 也走同一份读数 —— 有实例身份就是实例级 actor
    （`agent-G-<名册名>`），读不到才退回调用方给的角色名（直调 / 夹具逐字不变）。
    """
    from .. import identity as _IDENT

    return _IDENT.resolve_identity(store, "G", actor=str(actor or ""))


#: 覆盖守卫的拒信（`out_path` 指到一份既有、又不属于任何 `documents` 行的文件时）。
#:
#: 为什么放在模块级而不是函数里：`build_document` 在 `src_functions_gt200_lines` 那一格
#: 的边界上（三格不许抬，见 `scripts/check_three_cells.py`），而这段教法与 `out_path` 的
#: description 是同一句话 —— 同一句话只写一处，函数体也别为它长出七八行。
#:
#: 2026-11-22（G-ANCHOR）：末句从「要写主稿请用 `fs.edit` / `fs.write`」改成「主稿由
#: `doc.build_document` 渲染…别手写正文」——保留表补了 `("G", "prefix:manuscripts/G/")`，
#: 教法与锚必须同一笔改，否则两个窗口（模型照着教法写、被新锚拒）。
OUT_PATH_CLOBBER_MESSAGE = (
    "拒绝覆盖 {path}（已存在，{size} 字节，且它不是任何 documents 行的 "
    "`markdown_path`）：这个参数是生成 markdown 的落点，不是主稿 —— "
    "把它指到 `out/package/main.tex` 会把论文本体换成一份台账稿，"
    "而那是不可逆的（真机实测：26 KB 正文被覆盖成 4 KB，那一趟就此作废）。"
    "主稿由 `doc.build_document` 渲染（改已有稿走 `G.revise` / `G.refresh_markdown`），"
    "你只改它要的输入（claims / sections），别手写正文；要生成稿件就换一个没被占用的路径"
    "（缺省是 `<工作区>/manuscripts/G/<doc_id>.md`）。"
)


def build_document(
    store: Any,
    kind: str,
    title: str,
    *,
    claims: Sequence[Mapping[str, Any]],
    sections: Sequence[Mapping[str, Any]] | None = None,
    open_problems: Sequence[str] | None = None,
    out_path: Any = None,
    workspace_root: Any = None,
    actor: str = "agent-G",
    default_subdir: str = "manuscripts/G",
) -> dict:
    """写一行 `documents`，并把 markdown 渲染到工作区内。返回落库后的行 dict。
    顺序刻意如此：先逐条机械检查 → 再核引用是否存在 → 再分配 ID → 再渲染 → 最后提交。这样任何一条不合规的断言、任何一条指向不存在对象的引用，都不会换来一个"半成品稿件 + 一个已经烧掉的
    doc_id"。
    为什么 markdown 在工作区内渲染（而不是返回字符串了事）：`markdown_path` 是 FC-02 追溯链的一环 —— 稿件必须有一个可被人打开的落点，否则"H 审的是哪个版本"就无法回答。
    ## 引用必须真的存在（本函数曾经的缺陷）
    `scan_claim` 只查"`citations` 非空"，从不解析 `lit:` / `rel:` / `exp:`指向的对象是否存在。于是 `citations=["lit:9999"]` 会照样写库
    + 渲染，直到事后 `verify` 才报 `dangling_citation` —— 而那时坏引用已经进了稿件。现在写库前用 `check_citations` 核一遍四张表；有坏引用就整笔不写，并把每一
    条坏引用逐条列进失败详情（`kind="dangling_citation"`）。
    ## `evidence_kind="proof"` 的证据锚（`D-1`）
    引用存在还不够：一条自报 `proof` 的断言即使引用都存在，也可能"没有任何形式化检查参与过"（实测四种形态全部写库成功，见 `temp/r2-d1-probe.txt`）。所以紧接着再跑 
    `check_proofs`：必须有 `exp:` 引用、那条实验必须是 proof 级、必须有 `proof_location`、且那个文件必须真的在盘上。
    """
    if kind not in S.DOC_KINDS:
        raise ValueError(f"kind 必须是 {S.DOC_KINDS} 之一，收到 {kind!r}")
    # `kind=research` 是 D 的研究稿那一档（写侧 `agent_d.write_report` → `record_research_report`）：
    # 工具面的 enum 已经把它摘掉了（`BUILDABLE_DOC_KINDS`），这一句是给脚本模式 / 直接调
    # handler 的那条路留的同一道闸 —— 两处说同一件事，绕开模型面也造不出 D 的那一行。
    if kind == S.RESEARCH_DOC_KIND:
        raise ValueError(
            f"kind={S.RESEARCH_DOC_KIND!r} 只由 D 的研究稿写侧产生（`agent_d.write_report` → "
            "`doc_tools.record_research_report`），`doc.build_document` 不造 research 稿 —— "
            "G 的稿件用 note / survey / paper 三档")
    if not str(title or "").strip():
        raise ValueError("title 不能为空")
    root = Path(workspace_root).resolve() if workspace_root else Path(store.root).resolve()
    # ---- 成文门（业主 2026-11-17 DOCGATE1；判据 `tests/test_build_document_needs_sign_or_base.py`）
    # 与 `doc.write_mapping` 是同一处实现（`researchbase.writing_gate`，不复制一份判据）：
    # 签与地基两样都没有 ⇒ 受控拒 + 四项读数，一个字节都不写。真机现场见
    # `temp/inv1/REPORT-inv1.md` §2：G 在零签时成文，比全趟第一份签早 67 秒。
    from .. import researchbase as RB
    # K10：成文门的凭据面按这份稿自己引的链读（`claims[].citations` 的 `stmt:`），
    # 不再读工作区全局读数 —— 别人的稿有签不许算我有签，别人的稿没送审也不许拦我。
    gate = RB.writing_gate(store, claims=claims)
    if gate["refuse"]:
        raise DocToolError(gate["reason"], kind=gate["kind"], details=gate["details"])
    norm = normalize_claims(claims)
    secs: list[dict] = []
    for i, s in enumerate(sections or [], 1):
        if not isinstance(s, Mapping) or not str(s.get("heading") or "").strip():
            raise ValueError(f"sections[{i}] 必须是含 heading 的对象")
        secs.append({"heading": str(s.get("heading")), "body": str(s.get("body") or "")})
    probs = [str(x) for x in (open_problems or [])]

    # 引用核对要读 literature/relations/experiments/eval_results ⇒ 一并纳入锁集合。
    # `Store.tx` 按 LOCK_ORDER 固定顺序加锁（store.py:318），所以多声明几张表
    # 不会引入加锁顺序问题；而放在同一笔事务里，"核引用"与"写 documents"
    # 看到的是同一个快照（在事务外先查、再另开事务写，中间有 TOCTOU 窗口）。
    with store.tx(
        "documents",
        "literature",
        "relations",
        "experiments",
        "eval_results",
        # `statements` 必须在这里（2026-10-09，T1 第 20 趟实测抓出来的缺口）：
        # `check_citations` 按 `_CITATION_TABLES`（= `schema.CITATION_PREFIXES`，六张表）
        # 逐条核引用，而 `stmt:` 指的正是 `statements`。原先这一笔只声明了五张表 ⇒
        # 任何引用我们自己命题的稿件（`citations: ["stmt:0001"]`，正是提示词教的那种写法）
        # 都会在事务里读一张没声明的表 ⇒ `存储故障：事务未声明表 statements` ⇒
        # 整笔不写库、`documents` 永远是 0 行（P9 因此红了三趟）。
        # 教训与 S1g 那条同族：读哪些表由判据决定，声明必须与判据同源。
        "statements",
        actor=actor,
        note="build_document",
    ) as tx:
        cites = check_citations(tx.rows, norm, citing_kind=kind)
        if not cites["checked"]:
            # 理论上不可达（store 非空就 checked=True）；留着是为了让"没法查"这条
            # 状态有出口，而不是在某次重构里悄悄退化成"当作查过了"。
            raise DocToolError(
                f"无法核对引用是否存在：{cites['reason']}",
                kind="citation_check_not_possible",
                details={"created": False, "citation_check": cites},
            )
        if cites["missing"]:
            bad = "；".join(
                f"[{m['claim_id']}] {m['citation']!r}：{m['why']}" for m in cites["missing"]
            )
            raise DocToolError(
                f"稿件里有 {len(cites['missing'])} 条引用指向**不存在**的对象，整笔不写库：{bad}。"
                "引用一个不存在的代号，等于把外部结论当成自己的结论（FC-02）——"
                "`scan_claim` 只看 citations 非空，查不出这一点，所以必须在这里用真实数据核。",
                kind="dangling_citation",
                details={"created": False, "citation_check": cites, "missing": cites["missing"]},
            )
        # ---- `D-1`：proof 级断言必须真的挂在一份形式化证据上（判据见 `check_proofs`）
        proofs = check_proofs(tx.rows, norm, workspace_root=root)
        if not proofs["checked"]:
            raise DocToolError(
                f"无法核对 proof 级断言的证据：{proofs['reason']}",
                kind="proof_check_not_possible",
                details={"created": False, "proof_check": proofs},
            )
        if proofs["problems"]:
            bad = "；".join(f"[{p['claim_id']}] {p['detail']}" for p in proofs["problems"])
            raise DocToolError(
                f"稿件里有 {len(proofs['problems'])} 条 proof 级断言的证据不成立，整笔不写库：{bad}。"
                "`evidence_kind='proof'` 享受的是最高一档的证据待遇，所以在写入现场就要"
                "指向一条真的跑过检查器的实验行、并且给出一个盘上真的存在的落点 —— "
                "否则报告里会出现'看起来有形式化背书'的结论（`D-1`）。",
                kind="proof_evidence_not_found",
                details={"created": False, "proof_check": proofs, "problems": proofs["problems"]},
            )
        doc_id = tx.alloc_id("doc")
        rel, absolute = resolve_out_path(root, out_path, doc_id, default_subdir)
        # ---- 覆盖守卫（draft/37 §91：一次调用把交付物覆盖成生成物，26,155 字节正文被 3,992
        # 字节台账稿覆盖，不可逆）。判据：只允许覆盖本动作自己的产物（documents 的 markdown_path），
        # 其余既有文件一律拒；判据放在写之前（「覆盖了再道歉」对论文正文没有意义）。
        ours = {str(r.get("markdown_path") or "") for r in tx.rows("documents")}
        if absolute.exists() and rel not in ours:
            size = absolute.stat().st_size
            raise DocToolError(
                OUT_PATH_CLOBBER_MESSAGE.format(path=rel, size=size),
                kind="out_path_would_clobber",
                details={"created": False, "out_path": rel, "bytes": size,
                         "is_registered_markdown": False},
            )
        _owner_ident = _document_owner(store, actor)
        row = S.Document(
            doc_id=doc_id,
            kind=kind,
            title=str(title),
            markdown_path=rel,
            sections=secs,
            claims=norm,
            open_problems=probs,
            status="draft",
            review_rounds=0,
            revision=1,
            created_at=S.now_iso(),
            updated_at=S.now_iso(),
            created_by=str(_owner_ident.get("actor") or actor or "agent-G"),
        )
        row.owner_task = str(_owner_ident.get("task_id") or "")
        row.owner_instance = str(_owner_ident.get("instance") or "")
        row.owner_instance_code = str(_owner_ident.get("instance_code") or "")
        # 内容哈希由写侧算一次（`draft/30` §T4-A）：没有它，审批与内部引用都
        # 钉不住"审/引的是哪一版"。算法只有一份实现（`signatures`），读侧会重算比对。
        from .. import signatures as SIG

        row.content_sha256 = SIG.content_sha256_of(row.to_dict())
        # 显式校验一次，让错误在写入前带着"哪一句话"抛出，而不是等到提交阶段
        # 变成一句泛泛的 "documents.rows[0] 校验失败"。
        row.validate()
        payload = row.to_dict()
        markdown = render_markdown(payload, dependencies=[])
        tx.upsert("documents", payload)
        # 文件写在事务体内：写失败 ⇒ 事务回滚 ⇒ 不会留下"有行没文件"的悬空指针。
        # （反过来"有文件没行"最多是一个无主的 md，可人工清理，危害小得多。）
        try:
            absolute.parent.mkdir(parents=True, exist_ok=True)
            absolute.write_text(markdown, encoding="utf-8", newline="\n")
        except OSError as e:
            raise ValueError(f"渲染 markdown 失败（{absolute}）：{type(e).__name__}: {e}") from e
        # `D-44`：这一行是中间产物 ⇒ 记下盘上那份 markdown 的字节 sha256
        # （唯一口径 `artifacts.sha256_of`，不接收任何传进来的值）。
        # 必须写在文件落盘之后：改前的现场就是"记的 sha 与盘上那份对不上"。
        # 它是人工追溯用的读数，不作任何收工门判据（见 `record_markdown_artifact`）。
        # 甲（2026-11-11）：同一条事件里再记"正文"那一份（paper = out/package/main.tex）。
        _body_rel, _body_abs = body_artifact_of(root, payload)
        record_markdown_artifact(tx, doc_id, rel, absolute,
                                 body_rel=_body_rel, body_absolute=_body_abs)
    # ---- 产物归属（`ARTIFACTS.jsonl`）：写完 + 事务提交之后才登记。
    #
    # 为什么不在事务体内（文件写就在体内）：登记失败若让事务回滚，盘上会留下一份
    # 已渲染但没有 `documents` 行的 markdown；下一次同一 `out_path` 的调用会
    # 撞上上面的覆盖守卫（`rel` 不在 `ours` 里 ⇒ 拒写）—— 一次登记失败换来一个
    # 只能手工清理的死角。放在提交之后：产物与行都在，"这一条没有归属"这件事由
    # 异常大声说出（`kind=artifact_not_registered`），而不是被回滚掩盖。
    _entry, _reg_problem = register_markdown_artifact(
        root, rel=rel, doc_kind=payload.get("kind"), producer=actor,
        store=store, role="G",
        task_id=str(_owner_ident.get("task_id") or ""),
        instance_code=str(_owner_ident.get("instance_code") or ""),
        identity_conflict=str(_owner_ident.get("conflict") or ""),
        note=f"doc:{doc_id} 由 doc.build_document 渲染（kind={payload.get('kind')}）")
    if _reg_problem:
        raise DocToolError(
            f"{_reg_problem}。稿件已落库（doc:{doc_id}）且已写盘（{rel}），"
            "但这条路径没有产物归属登记 ⇒ 这次调用按失败报（重跑会多一条 documents 行，"
            "先补登记再决定要不要重跑：`agentflow artifacts record <路径> --producer "
            f"{str(actor or 'G')}`）",
            kind="artifact_not_registered",
            details={"created": True, "doc_id": str(doc_id), "path": str(rel),
                     "problem": _reg_problem},
        )
    return payload


#: `record_research_report` 的事件注记（口径只有一处：写侧与判据都读它）。
RESEARCH_REPORT_NOTE = "D 的初步研究报告（写侧 agent_d.write_report，kind=research）"


def record_research_report(
    store: Any,
    *,
    rel: str,
    text: str,
    title: str,
    claims: Sequence[Mapping[str, Any]] = (),
    sections: Sequence[Mapping[str, Any]] = (),
    open_problems: Sequence[str] = (),
    actor: str = "agent-D",
) -> dict:
    """给 D 已经渲染好的一份研究稿落一行 `documents`（kind=`research`），与文件同一笔事务。

    ## 为什么它不住在 `agent_d/write_report.py` 里

    `documents` 的写口只有这一份文件（`doc.build_document` / `doc.register_dependency`），
    并发轴的写点扫描（`tests/test_write_sets_match_their_write_points.py`）按文件把
    `documents` 算给这份文件的通道。把第二处 `tx.upsert("documents", …)` 写进
    `agent_d/` 会让"实际写点"与 `WRITE_SETS["D"]` 当场分家（而 `WRITE_SETS` 的真身在
    `specs/d.py`，本笔按授权不动它）—— 于是写口留在这里、由 D 调它，读侧与判据
    只需要认"`documents` 里 `kind=research` 那一行"。

    ## 顺序（与 `build_document` 同上一条纪律）

    行与文件在同一笔事务里：先 `upsert` 行、再写盘（写失败 ⇒ 事务回滚 ⇒ 不会留下
    "有行没文件"的悬空指针）。反过来"有文件没行"由读侧如实说成「没有台账行」。

    ## 与 `build_document` 刻意不同的三处（都不是省略，是判据不同）

    1. 不走成文门（`researchbase.writing_gate`）。那扇门问"有没有签/地基"，是
       *成文* 的门；D 的研究稿恰恰要能写"这一趟一条签都没有、所以没有结论"——
       真机 `lp-ball-6` 的形态（`documents 1` / `vsigns 0`）在这里不是缺陷，是读数。
    2. 不渲染 markdown。正文由 `writer` 自己渲染好了传进来（它带携带单与审计节，
       `render_markdown` 渲染不出那两节）。本函数只写它、并记它的字节 sha。
    3. 不核 `citations` 指向的对象是否存在（`check_citations`）。D 的断言引的是
       `rel:` / `lit:` / `stmt:` / `exp:`，而那些代号是 `write_report` 从
       `trace_question` 的返回值里抄回来的（同一趟刚读过），不是模型编的；
       真机口径见 `agent_d.write_report` 调 `trace_question` 之后读的 `claims`
       （`ev.get("claims")`：代号与那批关系行是同一趟返回的）。

    ## 三态

    * `rel` / `text` 形态不成立（绝对路径、`..`、空正文）⇒ `ValueError`，一个字节不写；
    * 盘上那份文件读不到（刚写完又被删）⇒ `sha256` 留空 + `problem` 写原因（读数，不上抛）；
    * 同一路径第二次调用 ⇒ 复用那一行的 `doc_id` 并 `revision += 1`（一个稿号 = 一份文件；
      重写同一份不是"多一份稿"，也不是"同一版"）。
    """
    root = Path(str(getattr(store, "root", "") or "")).resolve()
    rel_text = str(rel or "").strip().replace("\\", "/")
    if not rel_text:
        raise ValueError("record_research_report 需要 `rel`（工作区相对路径）")
    if rel_text.startswith("/") or ":" in rel_text or ".." in rel_text.split("/"):
        raise ValueError(
            f"record_research_report 的 `rel` 必须是工作区内的相对路径，收到 {rel!r}"
            "（越界写盘是沙箱契约问题，不是排版问题）")
    if not str(text or "").strip():
        raise ValueError("record_research_report 的 `text` 不能为空：一份空的报告不该有台账行")
    if not str(title or "").strip():
        raise ValueError("record_research_report 的 `title` 不能为空")
    absolute = root / rel_text
    _ident = {}
    try:
        from .. import identity as _IDENT

        _ident = _IDENT.resolve_identity(store, "D", actor=str(actor or "agent-D"))
    except Exception:  # noqa: BLE001 —— 身份读不出来只是归属格空着，不该挡住报告落库
        _ident = {}
    with store.tx("documents", actor=actor, note=RESEARCH_REPORT_NOTE) as tx:
        prev = next((dict(r) for r in tx.rows("documents")
                     if str(r.get("markdown_path") or "").replace("\\", "/") == rel_text
                     and str(r.get("kind") or "") == S.RESEARCH_DOC_KIND), None)
        doc_id = str((prev or {}).get("doc_id") or "") or tx.alloc_id("doc")
        row = S.Document(
            doc_id=doc_id,
            kind=S.RESEARCH_DOC_KIND,
            title=str(title),
            markdown_path=rel_text,
            sections=[{"heading": str(s.get("heading") or ""),
                       "body": str(s.get("body") or "")} for s in (sections or ())],
            claims=[dict(c) for c in (claims or ())],
            open_problems=[str(x) for x in (open_problems or ())],
            status="draft",
            review_rounds=0,
            revision=int((prev or {}).get("revision") or 0) + 1,
            created_at=str((prev or {}).get("created_at") or "") or S.now_iso(),
            updated_at=S.now_iso(),
            created_by=str(_ident.get("actor") or actor or "agent-D"),
        )
        row.owner_task = str(_ident.get("task_id") or "")
        row.owner_instance = str(_ident.get("instance") or "")
        row.owner_instance_code = str(_ident.get("instance_code") or "")
        from .. import signatures as SIG

        # 内容哈希与 `build_document` 同一个口径（算的是这一行本身，不含它自己那一格）。
        row.content_sha256 = SIG.content_sha256_of(row.to_dict())
        row.validate()
        payload = row.to_dict()
        tx.upsert("documents", payload)
        try:
            absolute.parent.mkdir(parents=True, exist_ok=True)
            absolute.write_text(str(text), encoding="utf-8", newline="\n")
        except OSError as e:
            raise ValueError(f"写研究稿失败（{absolute}）：{type(e).__name__}: {e}") from e
        _body_rel, _body_abs = body_artifact_of(root, payload)
        artifact = record_markdown_artifact(
            tx, doc_id, rel_text, absolute, body_rel=_body_rel, body_absolute=_body_abs)
    out = dict(payload)
    #: 盘上那份字节的 sha 读数（`D-44` 的同一口径）。键名带 `_` 前缀：它不是行的一格，
    #: 只给调用方带进自己的返回值/日志。
    out["_artifact"] = artifact
    return out


def _check_dependency_sources(
    tx: Any,
    *,
    status: str,
    source_lit_id: str | None,
    source_experiment_id: str | None,
    source_stmt_id: str | None,
) -> None:
    """在事务里用真实数据核"被依赖的那一端"（`register_dependency` 的那块装配）。

    `schema.Dependency.validate` 只能检查"`status='closed'` 时字段非空" —— 它看不见
    `literature` / `experiments` / `statements` 表，所以"那个 lit_id / 那个命题号真的
    存在吗"必须在这里用事务里的行核一遍。本函数不生产任何值：核不过就抛
    `ValueError`（拒信逐条说清是哪一档），核过了就返回 `None`。

    ## 严格规矩 A（业主 2026-10-22：「转写是提示词侧点一下就行……其它要严格」）
    `source_stmt_id` 必须按"实际收录过的序号"回填：任何 status 都核，不再只在
    `status='closed'` 时核（一条 `dangling` 边指着一个不存在的号同样是坏数据：
    它在盘上长得像"这条结论依赖某条命题"，而那条命题根本不存在）。

    三态，各给一条能行动的理由，绝不当成通过：
      ① 那个号不在 `statements` 里 ⇒ 不存在；
      ② 在册但状态不是 `active` ⇒ 没 closed（`pending_definition` / `disputed` /
         `refuted` / `superseded` 都不是依据；口径直接读
         `schema.STATEMENT_UNUSABLE_STATUSES`，不在这里另立第二份名单）；
      ③ `statements` 读不出来 ⇒ 没查成（读不到绝不等价于"核过了"，也不等价于
         "库里没有这一条"）。
    为什么必须在写入期核：verify 的依赖闭合审计只看得到盘上已经有的行，一条回填错的
    序号进了库之后，"这条结论靠什么站着"就已经答错了，而报告照样亮绿。
    """
    if source_stmt_id is not None:
        try:
            stmt_rows = list(tx.rows("statements"))
        except Exception as exc:  # noqa: BLE001 —— 读不到要如实说，不许当成通过
            raise ValueError(
                f"source_stmt_id={source_stmt_id!r} 没查成：statements 表读不出来"
                f"（{type(exc).__name__}: {exc}）⇒ 拒绝写入。三态纪律：'读不到'不是"
                "'核过了'，也不是'库里没有这一条'—— 先用 `agentflow verify` 定位"
                "（必要时 `agentflow rebuild` 重建），再登记这条边"
            ) from None
        # 按号定位走查口（口径一）；`stmt_rows` 是事务里刚读出来的那一批行。
        anchor = SL.by_id(rows=stmt_rows, stmt_id=source_stmt_id)["row"] or None
        if anchor is None:
            raise ValueError(
                f"source_stmt_id={source_stmt_id!r} 不存在：statements 表里没有这一行"
                f"（表里现有 {len(stmt_rows)} 条命题）。依赖边必须按实际收录过的序号"
                "回填，不许指一个还没进库的号 —— 指一条不存在的命题，"
                "'这条结论靠什么站着'就答不出来（`draft/97` §15.0 的第四种来源）"
            )
        anchor_status = str(anchor.get("status") or "").strip()
        if anchor_status != "active":
            shown = anchor_status or "（空）"
            raise ValueError(
                f"source_stmt_id={source_stmt_id!r} 没 closed：那一行的 "
                f"statements.status={shown!r}，只有在册可用的 'active' 才算已闭合"
                f"（这几档都不是依据：{S.STATEMENT_UNUSABLE_STATUSES}）。"
                "要么先让那条命题走到 active，要么这条边不许写成依赖它 —— "
                "拿一条待补定义/有争议/被证否/被取代的命题当依据，是一条空头支票"
            )
    if status == "closed":
        if source_lit_id is not None and not any(
            str(r.get("lit_id")) == source_lit_id for r in tx.rows("literature")
        ):
            raise ValueError(
                f"status='closed' 但 literature 表里没有 lit_id={source_lit_id!r}。"
                "**schema 查不出这一点**（它只能查'字段非空'）—— 依赖闭合必须由 G 用真实数据核："
                "引用一篇不存在的文献，等于把外部结论当成了自己的结论（FC-23）"
            )
        if source_experiment_id is not None and not any(
            str(r.get("experiment_id")) == source_experiment_id for r in tx.rows("experiments")
        ):
            raise ValueError(
                f"status='closed' 但 experiments 表里没有 experiment_id={source_experiment_id!r}。"
                "依赖闭合必须核到**已入库**的来源（FC-23）"
            )
        # `source_stmt_id` 那一档的核已经提到事务开头（规矩 A：任何 status 都核，
        # 三态分开命名）—— 这里刻意不留第二份判据：同一件事两处实现，漂移时
        # 没有任何东西会红。


def register_dependency(
    store: Any,
    used_by: str,
    kind: str,
    label: str,
    *,
    source_lit_id: str | None = None,
    source_experiment_id: str | None = None,
    source_stmt_id: str | None = None,
    path_group: int = 1,
    proof_no: int = 1,
    page_range: Any = None,
    quote: str = "",
    status: str = "dangling",
    status_reason: str = "",
    actor: str = "agent-G",
) -> dict:
    """登记一条外部依赖（FC-23）。返回落库后的行 dict。
    ## 为什么"closed 必须指向已入库来源"要在这里再核一遍
    `schema.Dependency.validate` 只能检查"`status='closed'` 时字段非空" ——它看不见 `literature` / 
    `experiments` / `statements` 表，因此一个不存在的 lit_id 也能通过 schema。而"这个 lit_id 真的存在"正是"依赖闭合"的全
    部含义。所以第一道闸必须在 G 手里用真实数据核：字段非空 ≠ 来源存在。
    第二道闸（依赖集的可查询闭合性）由 H/verify 侧的重算负责 —— 两道闸缺一不可：一个查"引用长得对不对"，一个查"引用的东西在不在"。
    ## 第四种来源与"多组路径"（2026-10-09，业主两句裁定）
    `source_stmt_id`：被依赖的那一端是我们自己的一条命题（定理用到定理、定理用到某个概念）。此前那种边无处安放（`draft/97` §15.0 的 E2：字段
    表里没有它），于是"承重链"在数据面上断在命题之间。
    `path_group`：证明路径不唯一 ⇒ 一条定理可以有多组依赖（两个文献各有证明、或一条更漂亮的路径）。同一 `used_by` + 同一 `path_group`
    = 一条路径（组内 AND：都要走通）；不同 `path_group` = 可选路径（组间 OR：任一走通即可）。 B 那一侧交的是二维列表，秘书按外层下标写这一列（`Secretary.record_statement`）。
    ## 规矩 A（业主 2026-10-22）：`source_stmt_id` 按"实际收录过的序号"回填
    给了 `source_stmt_id` 的任何一条边（不分 status）在写入前都要过三态判定：那个号在
    `statements` 里存在吗 / 它 `active` 吗（口径取自 `schema.STATEMENT_UNUSABLE_STATUSES`）/
    `statements` 读得出来吗。三条读数各自有拒绝理由（"不存在" / "没 closed" / "没查成"），
    而不是一句"依赖不合法"；读不到绝不当成通过。判据在
    `tests/test_dependency_strictness.py`。
    ## TOOLFACE-SHARD4（业主 2026-11-22 三段格式）：从模型面搬下来的原文
    摘要里原来那句「`closed` 前核 `lit_id`/`experiment_id`/`stmt_id` 已入库；
    `dangling`/`external_unavailable` 必须写 `status_reason`」讲的是三道实现判据
    （逐 id 的存在性核对 + 状态词表 + 拒信理由），按「实现只留注释」留在这里；
    上面「为什么 closed 必须指向已入库来源」那两段就是它的本体，模型面只留
    「来源已在册」这条能力边界与参数名（`source_stmt_id` / `path_group`）。
    """
    if not str(used_by or "").strip():
        raise ValueError("used_by 不能为空（依赖必须挂到某个具体的使用点，如 'doc:0001#claim-3'）")
    if kind not in S.DEP_KINDS:
        raise ValueError(f"kind 必须是 {S.DEP_KINDS} 之一，收到 {kind!r}")
    if status not in S.DEP_STATUSES:
        raise ValueError(f"status 必须是 {S.DEP_STATUSES} 之一，收到 {status!r}")
    if not str(label or "").strip():
        raise ValueError("label 不能为空（依赖要说清「引的是哪一条」，否则接手的人无从查起）")
    pr = _coerce_page_range(page_range)

    if status in ("dangling", "external_unavailable") and not str(status_reason or "").strip():
        raise ValueError(
            f"status={status!r} 时必须写 status_reason。"
            "只标一个状态而不说原因，等于把问题记了一笔却没人能接手"
            + ("（external_unavailable 尤其要说清「是哪本书/哪篇、为什么拿不到」）" if status == "external_unavailable" else "")
        )
    if status == "closed" and not (source_lit_id or source_experiment_id or source_stmt_id):
        raise ValueError(
            "status='closed' 必须指向一个已入库来源（source_lit_id / source_experiment_id / "
            "source_stmt_id）—— 2026-10-09 起第四种来源是'我们自己的一条命题'")
    if kind == "experiment" and not source_experiment_id:
        raise ValueError("kind='experiment' 的依赖必须给 source_experiment_id")
    if source_lit_id is not None:
        S.require_id(source_lit_id, "source_lit_id")
    if source_experiment_id is not None:
        S.require_id(source_experiment_id, "source_experiment_id")
    if source_stmt_id is not None:
        S.require_id(source_stmt_id, "source_stmt_id")
    # ---- 被依赖的那一端最多给一个（与 `schema.Dependency.validate` 的"四选一"同一口径）。
    # 在这里先判一次是为了给出能行动的话（schema 那句话在事务里抛，读的人手里
    # 只有"最多给一个"，而这里能点名是哪两个撞上了）。
    ends = [("source_lit_id", source_lit_id), ("source_experiment_id", source_experiment_id),
            ("source_stmt_id", source_stmt_id)]
    given = [name for name, value in ends if value]
    if len(given) > 1:
        raise ValueError(
            f"被依赖的那一端最多给一个（给了 {given}）：给两个就说不清这条边到底依赖谁 —— "
            "要表达'两组证明路径'请用 `path_group`（同一 used_by 下组号从 1 起），"
            "一行一条边")
    try:
        group = int(path_group)
    except (TypeError, ValueError):
        raise ValueError(f"path_group 必须是正整数（收到 {path_group!r}）："
                         "同一 used_by + 同一组 = 一条路径（组内都要），不同组 = 可选路径") from None
    if group < 1:
        raise ValueError(
            f"path_group 必须是正整数（收到 {path_group!r}）：0 或负数会让'第几组'失去意义"
            "（同一 used_by + 同一组 = 一条路径，不同组 = 可选路径）")

    # ---- 多证明模型（业主 2026-10-22）：`used_by` 的 `#pN` 尾巴只在这里生成一次。
    # `proofloc` 是全仓拆/拼这个尾巴的唯一解析点（"台账上是第 2 条、读出来是第 1 条"
    # 这种错没有任何东西会报）。先按前缀分流：`doc:` 前缀的 `used_by` 也用 `#`
    # （`doc:0001#claim-3`，见 `dependencies_for_doc` 的归属判据），那个尾巴是 claim 号、
    # 不是证明号 —— 什么都不做，绝不往上拼。
    # 缺省 `proof_no=1` ⇒ 生成的 `used_by` 与改前逐字相同（canonical 不写尾巴）。
    try:
        no = int(proof_no or _PL.DEFAULT_PROOF_NO)
    except (TypeError, ValueError):
        raise ValueError(f"proof_no 必须是正整数（收到 {proof_no!r}）") from None
    if no < 1:
        raise ValueError(f"proof_no 必须是正整数（收到 {proof_no!r}）："
                         "第 0 条证明不存在（不带 `#pN` 等价于第 1 条）")
    if str(used_by).startswith("doc:"):
        if no > _PL.DEFAULT_PROOF_NO:
            raise ValueError(
                f"`doc:` 前缀的 used_by 没有证明号（收到 {used_by!r} + proof_no={no}）："
                "`doc:0001#claim-3` 的尾巴是 claim 号，证明号只挂在 `stmt:` 引用上")
        used_text = str(used_by)
    else:
        # 已经带着尾巴的写法先经 `proofloc` 归一到命题号，再挂上这一次的证明号。
        used_text = (str(used_by) if no <= _PL.DEFAULT_PROOF_NO
                     else _PL.used_by_of(_PL.parse_used_by(str(used_by))[0], no))

    with store.tx(
        "dependencies", "literature", "experiments", "statements",
        actor=actor, note="register_dependency"
    ) as tx:
        # ---- 证据/依赖面校验：一次受理、逐条核（规矩 A 与 FC-23 的两道闸都在
        # `_check_dependency_sources` 里：任何 status 都核 `source_stmt_id` 三态，
        # `closed` 再核 literature / experiments 的真实存在）。
        _check_dependency_sources(
            tx,
            status=status,
            source_lit_id=source_lit_id,
            source_experiment_id=source_experiment_id,
            source_stmt_id=source_stmt_id,
        )
        dep_id = tx.alloc_id("dep")
        row = S.Dependency(
            dep_id=dep_id,
            used_by=used_text,
            kind=kind,
            label=str(label),
            status=status,
            source_lit_id=source_lit_id,
            source_experiment_id=source_experiment_id,
            source_stmt_id=source_stmt_id,
            path_group=group,
            page_range=pr,
            quote=str(quote or ""),
            status_reason=str(status_reason or ""),
            created_at=S.now_iso(),
            created_by=actor,
        )
        row.validate()
        payload = row.to_dict()
        # FC-27：业主已批准（"凡是要识别产物归属哪个实例的地方都要用绝对编码"）；
        # noai_gate 仍报 required_approvals=2，本次只满足 1/2（业主 1 名）。
        #
        # 依赖行的写者归属（2026-12-09）：`created_by` 是 actor 展示名，
        # `owner_task` 是记录、`owner_instance` 是展示名、`owner_instance_code` 是身份
        # （2026-12-10）。`Dependency` 的数据类没有这三格，所以写在
        # `to_dict()` 之后（`store.upsert` 原样落 dict，`rebuild` 保留非 schema 键）。
        # 读不到号（直调 / 夹具）⇒ 不写，不拿 actor 顶替编码。
        try:
            from .. import ownership as _OWN

            _cells = _OWN.cells(store, "G", actor=actor)
            if _cells.get("code"):
                payload["owner_task"] = str(_cells.get("task_code") or "")
                payload["owner_instance"] = str(_cells.get("roster_name") or "")
                payload["owner_instance_code"] = str(_cells.get("instance_code") or "")
        except Exception:  # noqa: BLE001 —— 归属格读不到不该挡住依赖落库
            pass
        tx.upsert("dependencies", payload)
    return payload


def list_documents(
    store: Any, *, status: str | None = None, kind: str | None = None
) -> dict:
    """只读列举稿件。返回 ``{"count", "documents"}``。"""
    if status is not None and status not in S.DOC_STATUSES:
        raise ValueError(f"status 必须是 {S.DOC_STATUSES} 之一，收到 {status!r}")
    if kind is not None and kind not in S.DOC_KINDS:
        raise ValueError(f"kind 必须是 {S.DOC_KINDS} 之一，收到 {kind!r}")
    out: list[dict] = []
    for r in sorted(store.rows("documents"), key=lambda x: str(x.get("doc_id"))):
        if status is not None and r.get("status") != status:
            continue
        if kind is not None and r.get("kind") != kind:
            continue
        out.append(
            {
                "doc_id": r.get("doc_id"),
                "kind": r.get("kind"),
                "title": r.get("title"),
                "status": r.get("status"),
                "review_rounds": r.get("review_rounds"),
                "claim_count": len(r.get("claims") or []),
                "markdown_path": r.get("markdown_path"),
            }
        )
    return {"count": len(out), "documents": out}


# ---------------------------------------------------------------- 工具装配


def guard_result(fn: Any) -> Any:
    """把"业务失败"变成结构化结果，把"调用方写错了"与"环境故障"分开报。

    这里必须显式捕获 `StoreError`：它是 `RuntimeError`（`store.py:56`），
    而原先只捕 `ValueError`/`OSError` —— 于是 `store.rows`/`store.tx` 的
    "表坏了 / 锁超时 / 编号用尽"会逃出工具层，被 `base.py:381-382` 兜成一个
    没有任何类型信息的 `kind="unexpected"`，在脚本模式（直接调 handler）下更是
    直接抛。环境故障与调用方写错是两件事，必须能分开。
    """
    try:
        return ok(fn())
    except DocToolError as e:
        # 带结构化明细的校验失败：逐条明细原样透出（`missing` 等）
        return fail(str(e), kind=e.kind, **e.details)
    except ValueError as e:
        return fail(f"校验失败：{e}", kind="validation_error")
    except StoreError as e:
        return fail(f"存储故障：{e}", kind="store_error")
    except OSError as e:
        return fail(f"文件操作失败：{type(e).__name__}: {e}", kind="io_error")


@tool(
    "doc.scan_claim",
    "机械检查一条断言：有无引用、证据等级是否被夸大、否定是否分类",
    {
           "type": "object",
           "properties": {"claim": {"type": "object"}},
           "required": ["claim"],
           "additionalProperties": False,
           },
    side_effect="none",
    roles=_ROLES,
    scenario="断言交给 G 落稿之前，先自己查一遍",
    example="查一条断言：findings 逐条给证据，error_count 为 0 才算过",
    example_code=('doc.scan_claim(claim={"text": "p 群可解", "citations": ["lit:000001"], '
                  '"evidence_kind": "heuristic", "section": "2"})'),
    # 2026-10-15 补齐：这五格实跑都在返回里，而声明里没有。
    # 为什么这件事要紧（`draft/124` §15.2 的更正）：`returns` 只是台账/冻结快照的
    # 声明契约（`tools/base.py::ToolSpec`：description 不带 returns，模型面看不到它）。
    # 声明与实跑分家时，`status_axis` / `undecided_reason` 这两格三态读数就少了一处
    # 书面口径（判据/探针会红）—— 那不是"模型看不到"，模型面本来就不看 returns。
    # 而"没查成"与"查过没问题"必须靠这两格分开，这条三态纪律在台账与快照侧同样成立。
    returns="{'checked','claim_id','ok','findings','error_count','warning_count',"
            "'checked_fields','decided','revision_hash','status_axis','undecided_reason'}",
    tags=("document", "gate"),
)
def _doc_scan_claim(claim):
    """doc.scan_claim 的工具体（`T-8`：从 `register` 里搬出来，判据一条没改）。

    注入值（无）由装配期用 `partial` 绑定，
    所以模型看到的签名与搬移前逐字相同。
    """
    return ok(scan_claim(claim))

@tool(
    "doc.compose_claim",
    (
            "构造一条合规断言：`cross_check` 自动补「不构成证明」声明；无引用 / 否定未分类 / 过度声称 / 作废无原因在构造时就抛错。可带生命周期字段"
            ),
    {
           "type": "object",
           "properties": {
            "text": {"type": "string"},
            "citations": {"type": "array", "items": {"type": "string"}, "minItems": 1},
            "evidence_kind": {"type": "string", "enum": list(S.EVIDENCE_KINDS)},
            "section": {"type": "string"},
            "is_negative": {"type": "boolean"},
            "negation_kind": {"type": "string", "enum": list(S.NEGATION_KINDS)},
            "claim_id": {"type": "string"},
    # ---- §8.3 的生命周期字段（全部可选；判据见 claimanatomy.CLAIM_FIELDS）
            "kind": {"type": "string", "enum": list(CA.CLAIM_KINDS)},
            "status": {"type": "string", "enum": list(CA.CLAIM_STATUSES)},
            "proof_location": {"type": "string"},
            "numeric_evidence": {"type": "object"},
            "counterexamples": {"type": "array"},
            "frozen": {"type": "boolean"},
            "freeze_reason": {"type": "string"},
            "allowed_use": {"type": "string", "enum": list(CA.ALLOWED_USE_KINDS)},
            "scope_caveat": {"type": "string"},
            "revision_hash": {"type": "string"},
            "errata_ids": {"type": "array", "items": {"type": "string"}},
           },
           "required": ["text", "citations", "evidence_kind", "section"],
           "additionalProperties": False,
           },
    side_effect="none",
    roles=_ROLES,
    scenario="要把一条结论写成能过审的断言时",
    example="写一条 cross_check 断言：返回合规 claim，免责声明已带上",
    example_code=('doc.compose_claim(text="p 群可解", citations=["lit:000001"], '
                  'evidence_kind="cross_check", section="2")'),
    # 键名逐个从实现读出（`compose_claim`）：必有的 10 个键列在这里；
    # ②（LEDGER-RETURNS-FIX，2026-11-22）：`status` / `allowed_use` 是派生格
    # （`evidence_kind=proof ⇒ status='证'`；`cross_check ⇒ status='验' +
    # allowed_use='Remark only'`），改前声明一个字都没提 —— 而这两格正是 G14 降级闸与
    # `agent_g.hard_to_prove` 读的那两格。其余 §8.3 字段（kind/proof_location/
    # numeric_evidence/counterexamples/freeze_reason/frozen/errata_ids）给了才透出，
    # 仍不进键集合（否则就成了"承诺了却不保证给"）。
    returns=(
            "{'claim_id','section','text','evidence_kind','citations','is_negative',"
            "'negation_kind','disclaimer','revision_hash','scope_caveat','status','allowed_use'}"
            "（合规的 claim dict）；末两格由 evidence_kind 派生：proof ⇒ status='证'，"
            "cross_check ⇒ status='验' 与 allowed_use='Remark only'（不用调用方写）；"
            "其余 §8.3 字段给了才透出。"
            "失败：ok=False + kind=validation_error + message（含 issue code）"
            ),
    tags=("document", "compose"),
)
def _doc_compose_claim(**kw):
    """doc.compose_claim 的工具体（`T-8`：从 `register` 里搬出来，判据一条没改）。

    注入值（无）由装配期用 `partial` 绑定，
    所以模型看到的签名与搬移前逐字相同。
    """
    return guard_result(lambda: compose_claim(**kw))

@tool(
    "doc.list_documents",
    "只读列举稿件（代号/类型/标题/状态/审校轮次/断言数）",
    {
           "type": "object",
           "properties": {
            "status": {"type": "string", "enum": list(S.DOC_STATUSES)},
            "kind": {"type": "string", "enum": list(S.DOC_KINDS)},
           },
           "additionalProperties": False,
           },
    side_effect="read",
    roles=_ROLES,
    scenario="查有哪些稿、哪份待审或待改时（旧 documents/ 目录已退役）",
    example="按状态过滤；返回 count 与逐份稿件",
    example_code='doc.list_documents(status="in_review")',
    returns="{'count','documents':[{'doc_id','kind','title','status','review_rounds','claim_count','markdown_path'}]}",
    tags=("document", "read"),
)
def _doc_list_documents(_not_wired, store, status=None, kind=None):
    """doc.list_documents 的工具体（`T-8`：从 `register` 里搬出来，判据一条没改）。

    注入值（_not_wired, store）由装配期用 `partial` 绑定，
    所以模型看到的签名与搬移前逐字相同。
    """
    return _not_wired() if store is None else guard_result(lambda: list_documents(store, status=status, kind=kind))

@tool(
    "doc.build_document",
    "把 claims 与 sections 渲染成主稿并登记这份稿件；正文由它渲染，别手写；零签零地基时整笔拒",
    {
           "type": "object",
           "properties": {
            "kind": {"type": "string", "enum": list(BUILDABLE_DOC_KINDS)},
            "title": {"type": "string"},
            "claims": {
                "type": "array",
                "minItems": 1,
                "description": ("每条断言是一个对象。字段各有其位（2026-10-03，`draft/37` §86）："
                                "`evidence_kind='cross_check'` 的免责声明必须写在独立的 `disclaimer` 栏，"
                                "写进 `text` 里不算 —— T1 实测在这里连拒 7 次"),
                "items": {
                    "type": "object",
                    "properties": {
                        "text": {"type": "string", "description": "断言原文（读者看到的那句话）"},
                        # 刻意不写 `minItems`：那会让通用参数校验先报
                        # 「claims.[0].citations 至少 1 项」—— 它丢掉了"是哪一条断言"，
                        # 而 G 自己的闸门（`claimanatomy.scan_claim`）会报出带 claim_id 的那句。
                        # 要求写在描述里（模型看得见），强制留在能给出可读回执的那一层。
                        "citations": {"type": "array", "items": {"type": "string"},
                                      "description": ("必须非空（FC-02）："
                                                      + citation_prefix_examples()
                                                      + " 这类可回查的引用（前缀的全部"
                                                      "取值见 `schema.CITATION_PREFIXES`；"
                                                      "`doc:` 那一档还要带 "
                                                      "`#<断言>@<内容哈希前 16 位>`）。"
                                                      "没有引用的断言不许进稿件")},
                        "evidence_kind": {"type": "string", "enum": list(S.EVIDENCE_KINDS),
                                          "description": ("证据等级：proof / cross_check / heuristic。"
                                                          "注意没有 'own_result' 这个取值 —— "
                                                          "那是 `origin`（来源）的词表，不是这一栏的")},
                        "disclaimer": {"type": "string",
                                       "description": ("`evidence_kind='cross_check'` **必需**：逐字写"
                                                       "「数值交叉验证，不构成证明」。"
                                                       "它是这条断言的独立一栏，不写在 `text` 里")},
                        "section": {"type": "string", "description": "这条断言落在稿件的哪一节"},
                        "claim_id": {"type": "string", "description": "不给时按 text+citations 自动生成"},
                    },
                },
            },
            # 「2026-10-15 补」：这一格此前是光秃秃的 `{"type":"array","items":{"type":"object"}}`
    # —— 没有说明、没有 `properties`。后果是「形状不可达」：
    #   · 模型照它填，只能猜每个元素是什么；
    #   · 被拒之后框架会给"完整参数表"（`agent_loop._param_table`），
    #     而那张表「也是照 schema 打的」 ⇒ 它同样只会说 "sections: array"。
    # 真机读数（九趟 T5 的 `events.jsonl`）：因它的形状被拒 「11 次」
    # （"`sections.[N]` 必须是对象，收到 string" 6 次 ＋ "`sections[N]` 必须是含 `heading` 的对象" 5 次）。
    # 紧邻的 `claims` 那一格「有」详尽说明（还记着"T1 实测在这里连拒 7 次"）⇒ 这里当年是「漏了」。
    "sections": {
        "type": "array",
        "description": ("正文分节：**每个元素是一个对象** `{heading, body}`"
                        "（写成字符串会被拒 —— 实测被拒过 11 次）。"
                        "`heading` 必填且非空（那一节的标题），`body` 可缺省（markdown 正文）。"),
        "items": {
            "type": "object",
            "properties": {
                "heading": {"type": "string", "description": "这一节的标题（必填、非空）"},
                "body": {"type": "string", "description": "这一节的 markdown 正文（可缺省）"},
            },
        },
    },
            "open_problems": {"type": "array", "items": {"type": "string"}},
            "out_path": {"type": "string", "description":
                         "生成 markdown 的落点（工作区内相对路径；缺省 "
                         "`<工作区>/manuscripts/G/<doc_id>.md`）。它是这份稿件的渲染产物，"
                         "不是论文本体：指到 `out/package/main.tex` 会把论文正文换成台账稿"
                         "（真机实测：26 KB → 4 KB，不可逆）⇒ 既有的、不属于任何 "
                         "`documents` 行的文件一律拒绝覆盖；**主稿由 `doc.build_document` "
                         "渲染**（改已有稿走 `G.revise`、重画走 `G.refresh_markdown`），"
                         "你只改它要的输入（claims / sections），别手写正文"},
           },
           "required": ["kind", "title", "claims"],
           "additionalProperties": False,
           },
    side_effect="write_local",
    roles=_WRITER_ROLES,
    scenario="要交手稿或进展稿、且已有签或地基时：正文落 manuscripts/G/，别指到论文包",
    example="已有签或地基时落一份进展稿，回 doc_id 与落点；零签零地基则整笔拒",
    example_code=('doc.build_document(kind="note", title="进展", claims=[{"text": "p 群可解", '
                  '"citations": ["lit:000001"], "evidence_kind": "heuristic", "section": "2"}], '
                  'sections=[{"heading": "结果", "body": "..."}])'),
    # 键名从一个真实调用读出（`build_document`）：落库后的 documents 行
    # （`S.Document` 全字段，12 个）。
    returns=(
            "{'doc_id','kind','title','markdown_path','claims','sections','open_problems',"
            "'status','review_rounds','created_at','updated_at','created_by',"
            "'content_sha256','revision','review_verdict','reviewed_at','reviewed_by',"
            # 2026-12-15（G↔H 同型于 F↔V）：`documents` 行新增两格钉住 H 审的是哪一版
            # 论文正文（`reviewed_paper_sha256` 是 `out/package/main.tex` 的字节 sha，
            # `reviewed_paper_path` 是它的相对路径）。`build_document` 返回落库行的
            # 全字段 ⇒ 不声明模型就不知道这两格存在。
            "'reviewed_paper_sha256','reviewed_paper_path',"
            # FC-27：业主已批准（"续跑验证完美收工"）；noai_gate 仍报 required_approvals=2，本次只满足 1/2（业主 1 名）。
            # 2026-11-19（K11 行级归属）：`documents` 是两张有归属的表之一，落库行自带
            # 这两格（`rowscope.stamp` 按调用者身份现盖）—— 声明漏了它们，模型就不知道
            # 这两格存在，也就没法据它判"这一行是谁的"。
            # 2026-12-10（归属改按实例级绝对编码）：同一族第三格 `owner_instance_code`
            # 是身份（名册项出生号，同一实例跨 summon 不变）；`owner_instance` 降为展示名，
            # `owner_task` 降为记录。声明缺了第三格，模型就不知道这一格存在。
            # FC-27：业主已批准（"实例级绝对编码，不要用任务号"）；noai_gate 仍报
            # required_approvals=2，本次只满足 1/2（业主 1 名）。
            "'owner_task','owner_instance','owner_instance_code'}（落库后的 documents 行）；"
            "**meta.citation_coverage** = 这份稿子引了几条 `lit:`/`rel:`/`exp:`/`stmt:`/`doc:`/`eval:` "
            "+ 库里有多少可引的（含 `gaps` 与 `suggest_lit`/`suggest_rel` 样例，只报数不拦）；"
            "失败：ok=False + kind(dangling_citation/validation_error/store_error/io_error) + "
            "missing[]（逐条坏引用：claim_id/citation/kind/ref/why）+ created=False；"
            "成文门拒：kind=no_evidence_chain（零签且零有效地基 ⇒ **一个字节都不写**；"
            "另带 research_base（三态 + 逐格计数）/ signing（签数 / 待签稿）/ next_steps "
            "四项读数与「先拿签/先补地基，再来成文」）/ ledger_unreadable（台账读不到 ⇒ 没查成）"
            ),
    tags=("document", "write"),
)
def _doc_build_document(_not_wired, store, workspace, actor, kind=None, title=None, claims=None, sections=None, open_problems=None, out_path=None):
    """doc.build_document 的工具体（`T-8`：从 `register` 里搬出来，判据一条没改）。

    注入值（_not_wired, store, workspace, actor）由装配期用 `partial` 绑定，
    所以模型看到的签名与搬移前逐字相同。

    TOOLFACE-SHARD4（业主 2026-11-22 三段格式）：模型面上原来那句
    「写一行 documents 并渲染 markdown 到工作区内（机械检查 + 核对每条 citation
    指向的对象存在，两闸都过才落库；out_path 越界拒绝）」讲的是实现（哪张表 /
    两道闸），按「实现只留注释」搬到这里。模型面今天只说能力（渲染主稿、登记稿件、
    正文别手写）与用法（正文落 manuscripts/G/、别指到论文包）；`out_path` 指到
    `out/package/main.tex` 会把论文正文换成一份台账稿（真机实测 26 KB → 4 KB，
    不可逆），所以既有的、不属于任何 `documents` 行的文件一律拒绝覆盖 —— 那一条
    仍逐字写在 `out_path` 的参数说明里（它是用法：模型要选对落点）。
    """
    if store is None:
        return _not_wired()
    res = guard_result(
        lambda: build_document(
            store,
            kind,
            title,
            claims=claims,
            sections=sections,
            open_problems=open_problems,
            out_path=out_path,
            workspace_root=workspace,
            actor=actor,
        )
    )
    # 「这份稿子引了几条台账凭据 / 库里还有多少可引的」放进工具结果的 meta：
    # `agent_loop` 把 `meta` 一并给模型看（`out = {tool, ok, data, error, meta}`），
    # 而 `data` 是落库的那一行（它要算内容哈希、要被 schema 校验）⇒ 不许往里加键。
    if res.ok and isinstance(res.data, Mapping):
        try:
            res.meta["citation_coverage"] = citation_coverage(
                store.rows, res.data.get("claims") or [], citing_kind=str(kind or ""),
                # 盘上那个 `library/` 的根：判"真有全文"要看盘（状态说 ok 而文件没了
                # 是另一种"没查成"）。
                library_root=(Path(workspace) / "library") if workspace else None,
            )
        except Exception as exc:  # noqa: BLE001 —— 读数算出问题不许影响这笔写入
            res.meta["citation_coverage"] = {"readable": False,
                                             "reason": f"{type(exc).__name__}: {exc}"}
    return res

@tool(
    "doc.register_dependency",
    ("登记外部依赖（FC-23）：来源已在册；source_stmt_id 指我方命题，"
     "path_group 标证明路径（组内都要、组间任一）"),
    {
           "type": "object",
           "properties": {
            "used_by": {"type": "string"},
            "kind": {"type": "string", "enum": list(S.DEP_KINDS)},
            "label": {"type": "string"},
            "source_lit_id": {"type": "string"},
            "source_experiment_id": {"type": "string"},
            "source_stmt_id": {"type": "string"},
            "path_group": {"type": "integer",
                           "description": "证明路径的组号（从 1 起）。同一 used_by + "
                                          "同一组 = 一条路径（组内都要）；不同组 = 可选路径"},
            "page_range": {
                "type": "array",
                "items": {"type": "integer"},
                "minItems": 1,
                "maxItems": 2,
            },
            "quote": {"type": "string"},
            "status": {"type": "string", "enum": list(S.DEP_STATUSES)},
            "status_reason": {"type": "string"},
           },
           "required": ["used_by", "kind", "label"],
           "additionalProperties": False,
           },
    side_effect="write_local",
    roles=_WRITER_ROLES,
    scenario="一条证明用到外部结果、要对外部依赖面记账时",
    example="登记一条已闭合的文献依赖（来源要在册）；返回登记后的依赖行",
    example_code=('doc.register_dependency(used_by="stmt:000004", kind="theorem", '
                  'label="Hölder 不等式", source_lit_id="000001", status="closed")'),
    # 键名从一个真实调用读出（`register_dependency`）：落库后的 dependencies 行
    # （`S.Dependency` 全字段，2026-10-09 加 `source_stmt_id` 与 `path_group` 后 14 个；
    # 2026-10-15 补 `source_claim_id` / `source_doc_id` —— 它们是"这条依赖的「来源」"
    # 那一族的两格，此前只写在声明之外 —— `returns` 只是台账/冻结快照的契约
    # （`tools/base.py::ToolSpec`：description 不带 returns，模型面看不到它）。
    # 2026-12-10（归属改按实例级绝对编码）：同一族的第三格 `owner_instance_code` 是身份
    # （名册项出生号，同一实例跨 summon 不变）；`owner_instance` 降为展示名、`owner_task`
    # 降为记录。第三格由下面 `register_dependency` 写在 `to_dict()` 之后，声明同样要带上。
    # FC-27：业主已批准（"实例级绝对编码，不要用任务号"）；noai_gate 仍报
    # required_approvals=2，本次只满足 1/2（业主 1 名）。
    returns="{'dep_id','used_by','kind','label','source_lit_id','source_experiment_id','source_stmt_id','source_claim_id','source_doc_id','path_group','page_range','quote','status','status_reason','created_at','created_by','owner_task','owner_instance','owner_instance_code'}（落库后的 dependencies 行；`owner_task` / `owner_instance` / `owner_instance_code` 是 2026-12-09 归属改按绝对编码后行上的三格 —— 身份是第三格，另两格是记录与展示）",
    tags=("document", "dependency", "write"),
)
def _doc_register_dependency(_not_wired, store, actor, **kw):
    """doc.register_dependency 的工具体（`T-8`：从 `register` 里搬出来，判据一条没改）。

    注入值（_not_wired, store, actor）由装配期用 `partial` 绑定，
    所以模型看到的签名与搬移前逐字相同。
    """
    return (
    _not_wired()
               if store is None
               else guard_result(lambda: register_dependency(store, actor=actor, **kw))
    )

#: 装配清单（`T-8`）：`(工具体函数, 需要从装配期注入的名字)`。
#: 声明随函数走（`@tool` 写进 `fn.__tool_spec__`），这里只列装配要做的事。
_TOOL_FUNCTIONS: tuple[tuple[Callable[..., Any], tuple[str, ...]], ...] = (
    (_doc_scan_claim, ()),
    (_doc_compose_claim, ()),
    (_doc_list_documents, ('_not_wired', 'store')),
    (_doc_build_document, ('_not_wired', 'store', 'workspace', 'actor')),
    (_doc_register_dependency, ('_not_wired', 'store', 'actor')),
)


def register(
    registry: ToolRegistry,
    *,
    store: Any = None,
    root: Any = None,
    workspace_root: Any = None,
    actor: str = "agent-G",
    **_: Any,
) -> None:
    """装配 G 的稿件工具。

    依赖注入按名取（见 `tools.__init__._call_register`）。`store` 缺失时
    工具照样注册，但一调用就返回 `ok=False, kind="not_wired"` ——
    这比"悄悄不注册"或"静默返回空列表"都好：前者让装配期看不见，后者
    会让调用方把"没接线"读成"库里没有稿件"（FC-08）。
    """
    ws = workspace_root if workspace_root is not None else root
    if ws is None and store is not None:
        ws = store.root
    workspace = Path(ws).resolve() if ws is not None else None

    def _not_wired() -> Any:
        return fail(
            "doc 工具未接线（装配时未提供 store）⇒ **没查**，不是『库里没有稿件』",
            kind="not_wired",
        )

    _bound: dict[str, Any] = {}
    _bound['_not_wired'] = _not_wired
    _bound['store'] = store
    _bound['workspace'] = workspace
    _bound['actor'] = actor
    for _fn, _deps in _TOOL_FUNCTIONS:
        registry.register(replace(_fn.__tool_spec__,
                                  handler=partial(_fn, *[_bound[k] for k in _deps])))





    _register_paper_tools(registry, workspace=workspace, store=store)


# ---------------------------------------------------------------- 正文编译（`doc.paper_compile`）


def _resolve_project_root(workspace: Path | None, project: str) -> tuple[Path | None, str]:
    """把 `project` 解析成工作区内一个真实目录。返回 `(路径, 问题)`。

    与 `resolve_out_path` 同一个纪律：越界（绝对路径、`..`、跳到工作区外）一律拒。
    这一层要起子进程并把它的工作目录设成这个路径 —— 放宽等于把"跑什么、在哪跑"
    交给调用方，而工具层把那个能力定义成 `exec`（需要审批）。
    """
    raw = str(project or "").strip()
    if not raw:
        return None, "project 不能为空（它是正文所在的项目根，例如 projects/p6t2-research-x）"
    cand = Path(raw)
    if cand.is_absolute():
        return None, f"project 必须是工作区内的相对路径（收到绝对路径 {raw}）"
    if workspace is None:
        return None, "没接线：装配时既没给 workspace_root 也没给 store ⇒ 不知道该相对谁解析 project"
    root = workspace.resolve()
    # 2026-10-17（复跑 T1 暴露的缺陷 61）：「工作区本身就是项目根」时，角色只知道项目叫
    # `t1s`，会传 `project="t1s"`；原来拼成 `projects/t1s/t1s` ⇒ "项目目录不在盘上"。
    # 接受三种写法：`.`、工作区自己的名字、以及相对 `projects/` 的路径。
    if raw in (".", root.name):
        return root, ""
    target = (root / cand).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        return None, f"project 跑出工作区了：{raw}"
    if not target.is_dir():
        return None, f"项目目录不在盘上：{target}"
    return target, ""


def _paper_root(workspace: Path | None, project: str) -> Any:
    """解析项目根；失败时返回一个已经 `fail` 的结果（调用方直接返回它）。"""
    target, problem = _resolve_project_root(workspace, project)
    if target is None:
        return fail(f"论文包：{problem}", kind="bad_project", project=project)
    return target

def _paper_documents_count(workspace: Any, store: Any) -> tuple[int | None, str]:
    """这个工作区里 `documents` 有几行 —— `(行数, 读不成的理由)`。

    论文包必须有 `documents` 行（业主 2026-11-04 裁定）：H 的审校对象是 `documents`
    行，没有行 ⇒ H 永远不审 ⇒ 论文包这一环没有第三方。判据与 `doc.build_document`
    的成功判据同源（那一行是它建的），这里只读：不建行、不改行。

    三态：`(None, why)` = 没查成（表读不出来）；`(0, "")` = 确实一行都没有；
    `(n, "")` = n 行。没接线（`store is None`，判据夹具常这么建注册表）时读工作区里
    那张表文件（与 `Store` 同一个落点、同一个文件名定义 `schema.TABLES`），不因为
    "夹具没给 store" 就把这一格跳成通过。
    """
    if store is not None:
        try:
            return len(list(store.rows("documents"))), ""
        except Exception as exc:  # noqa: BLE001 —— 读不到是"没查成"，不是"没有行"
            return None, f"{type(exc).__name__}: {exc}"
    if workspace is None:
        return None, "装配时既没给 store 也没给 workspace_root ⇒ 读不到 documents"
    path = Path(workspace) / "data" / str(
        (S.TABLES.get("documents") or {}).get("file") or "documents.json")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return 0, ""
    except (OSError, ValueError) as exc:  # noqa: BLE001
        return None, f"`{path}` 读不出来（{type(exc).__name__}: {exc}）"
    rows = payload.get("rows") if isinstance(payload, Mapping) else payload
    if not isinstance(rows, Sequence) or isinstance(rows, (str, bytes)):
        return None, f"`{path}` 的 rows 不是数组（读到 {type(rows).__name__}）"
    return len(rows), ""


def _paper_compile(workspace: Path | None, project: str, timeout_sec: float,
                   *, store: Any = None) -> Any:
    """`doc.paper_compile`：把 `<项目根>/out/package/main.tex` 编成 `main.pdf`（框架内置编译）。

    它「不跑项目脚本」。旧路那一整套（`paper_render` / `paper_anchor` / `paper_build` /
    `paper_state` 四条工具 + `G.paper_package` 动作）随业主 2026-10-13 的裁定退场：
    「paper_package 里那些东西都是古早废案了，我们要智能体写文章」——
    正文由智能体自己写进 `out/package/main.tex`，框架只负责把它编成 PDF 并留下回执
    （现状与理由逐条写在 `draft/117`，实现只有一处：`agentflow.papercompile`）。

    ## 2026-11-04（业主裁定）：论文包必须先有 `documents` 行

    编译之前核一次 `documents`：一行都没有 ⇒ 受控拒绝（`paper_not_registered`，
    一个字节都不写），拒信点路「先用 `doc.build_document` 把这份论文落一行，再由
    H 审那一行」。理由逐字：收工门的 `paper` 那一格判的是"论文正文与回执一致"，
    而 H 的审校对象是 `documents` 行；没有行 ⇒ H 永远不审 ⇒ 论文包没有第三方。
    这一条不改 `papercompile.compile_paper`（它是纯编译器，判据夹具直调它不建表）；
    位置在工具层，与 `doc.write_mapping` 的成文门同一条纪律。

    ## TOOLFACE-SHARD4（业主 2026-11-22 三段格式）：从模型面搬下来的原文
    摘要里原来那句「引擎写完 PDF 却异常退出时，产物与退出码分两栏带回」是
    编译器的内部读数形态（`papercompile` 拿 `pdf_fresh` / `exit_codes` 两栏分开报），
    按「实现只留注释」留在本 docstring；模型面只留能力（编成 PDF、留回执、只编译）
    与返回值里的 `pages` / `exit_codes` / `pdf_fresh` 三个键名。
    """
    root = _paper_root(workspace, project)
    if not isinstance(root, Path):
        return root
    # 没有正文就先报 `paper_no_source`（保持原有三态：先看正文，再看登记）。
    if (root / "out" / "package" / PC.TEX_NAME).is_file():
        count, why = _paper_documents_count(workspace, store)
        if count is None:
            return fail(
                (f"论文包的 `documents` 读不出来（{why}）⇒ 这一格没查成、不编译："
                 "读不到「有没有论文行」就不许把 PDF 当论文包。"),
                kind="documents_unreadable", project=project)
        if int(count) <= 0:
            return fail(
                ("这份论文还没有 `documents` 行（`doc.build_document` 一次都没成功过）⇒ "
                 "不编译：没有那一行，H 就没有可审对象，论文包这一环没有第三方。"
                 "处置：先用 `doc.build_document` 把这份论文落一行（正文、断言、"
                 "引用一起交），再调 `doc.write_mapping`，最后回来 `doc.paper_compile`。"),
                kind="paper_not_registered", project=project,
                documents=0,
                next_steps=["doc.build_document", "doc.write_mapping", "doc.paper_compile"])
    got = PC.compile_paper(root, timeout_sec=timeout_sec)
    body = {
        "tri": got["tri"], "ok": got["ok"], "reason": got["reason"],
        "tex": got["tex"], "pdf": got["pdf"], "engine": got["engine"],
        "exit_codes": got["exit_codes"], "runs": got["runs"], "pages": got["pages"],
        "pdf_bytes": got["pdf_bytes"], "receipt_path": got["receipt_path"],
        "pdf_fresh": got["pdf_fresh"],
        "engine_stderr_tail": got["engine_stderr_tail"],
        "engine_stdout_tail": got["engine_stdout_tail"],
        "problems": got["problems"],
        "compile_log": got["compile_log"],
        "compile_stderr_log": got["compile_stderr_log"],
    }
    if got["tri"] == "not_applicable":
        return fail(f"还没有可编的正文：{got['reason']}", kind="paper_no_source", **body)
    if got["tri"] != "computed":
        return fail(f"编译没走成：{got['reason']}", kind="paper_compile_failed", **body)
    # R1：编译会改 `main.{tex,pdf}` 的字节数 ⇒ 立刻把验收表上那几格按台账现算
    # （同 `fs.write` 的写口收口；`check_closing` 仍只读）。
    if store is not None:
        try:
            from .. import closing as _CL

            _CL.refresh_acceptance_numbers(store, project_dir=str(root))
        except Exception:  # noqa: BLE001 —— 对齐失败不许把编译判成失败
            pass
    # 成功支写成字面量键表：让"返回了哪些键"静态可见（`tests/test_tools_branch_key_sets.py`
    # 的判据按调用点扫 `ok({…})`；写成 `ok(body)` 就成了"看不清"，那一格会红）。
    return ok({
        "tri": got["tri"], "ok": got["ok"], "reason": got["reason"],
        "tex": got["tex"], "pdf": got["pdf"], "engine": got["engine"],
        "exit_codes": got["exit_codes"], "runs": got["runs"], "pages": got["pages"],
        "pdf_bytes": got["pdf_bytes"], "receipt_path": got["receipt_path"],
        "pdf_fresh": got["pdf_fresh"],
        "engine_stderr_tail": got["engine_stderr_tail"],
        "engine_stdout_tail": got["engine_stdout_tail"],
        "problems": got["problems"],
        "compile_log": got["compile_log"],
        "compile_stderr_log": got["compile_stderr_log"],
    })


# ---------------------------------------------------------------- 论文对应表（`doc.write_mapping`）


#: `doc.write_mapping` / `doc.mapping_cells` 的声明文案所依据的实现事实 —— 唯一来源。
#:
#: 声明文案（summary / 参数说明 / returns）由 :func:`_mapping_declaration_texts` 从这里
#: 渲染；判据 `tests/test_doc_write_mapping_declaration_matches_papermapping.py` 读同一份
#: 事实，再拿 `papermapping` 的实际判定（`mapping_cells` / `is_numeric_theorem_row` /
#: `_lean_problems`）交叉核对 —— 声明与判据两边不各写一份字面量。
#:
#: 2026-11-05（`8b48065b` 之后）的四条实现事实（判据是 `8b48065b` 的实现，不是旧声明）：
#: 1. 凭据按通道：证明栏第 ① 段那份 `.py` 存在就填它（例子 / 实验不要求 E 已签成穷举）；
#: 2. 附加义务按档位：`numeric_evidence` / `exhaustion_note` / 索引四格 / 正文指回 E
#:    只压在定理类行（:data:`papermapping.STATEMENT_ENV_KINDS`）上；
#: 3. `file` 三档落点：理论定理行 = 包内相对；数值实验定理行 = 仓库根相对的程序；
#:    例子 / 实验行按通道也一样是仓库根相对；
#: 4. `doc.mapping_cells` 的空串有两种含义：通道为空（不适用）与「通道非空但这一档没有这一格」。
MAPPING_DECLARATION_FACTS: dict[str, Any] = {
    # 1. 凭据按通道：False = 不要求 E 先把它签成穷举（例子 / 实验的证明栏 ① 段就是凭据）。
    "credential_requires_signature": False,
    "credential_program_suffix": ".py",
    # 空通道（证明栏 ① 段既没有程序也没有 Lean 源码）时凭据两格必须都空。
    "empty_channel_requires_blank": True,
    # 2. 附加义务的档位（现读 `papermapping` 的唯一口径，不在这里另抄一份名单）。
    "additional_duty_kinds": tuple(PM.STATEMENT_ENV_KINDS),
    # 3. `file` 的三档落点：(档位代号, 声明里的那句落点)。代号只给判据读行为用。
    "file_tiers": (
        ("theory", "理论定理行写论文包内的相对路径"),
        ("numeric_theorem", "数值实验定理行写程序相对仓库根"),
        ("example_by_channel", "例子/实验行按通道写也相对仓库根"),
    ),
    # 4. `cells` 空串的两种含义：(代号, 声明里的那句含义)。代号只给判据读行为用。
    "empty_cell_meanings": (
        ("empty_channel", "通道为空、这一格不适用"),
        ("tier_not_present", "通道非空但这一档没有这一格"),
    ),
}

#: 中文数量词：`file` 几档 / 空串几种含义按事实条数现算（别在这里另写一个「三」）。
_NUM_CN: dict[int, str] = {1: "一", 2: "两", 3: "三", 4: "四", 5: "五", 6: "六"}


def _signature_clause(facts: Mapping[str, Any] | None = None) -> str:
    """「凭据那份程序要不要 E 先签成穷举」那半句（声明与判据共用这一个开关）。"""
    got = MAPPING_DECLARATION_FACTS if facts is None else facts
    return ("要求 E 已把它签成穷举" if got["credential_requires_signature"]
            else "不要求 E 已把它签成穷举")


def _credential_sentence(facts: Mapping[str, Any] | None = None) -> str:
    """凭据那一句：有程序就填那份 `.py`（签不签穷举由 :func:`_signature_clause` 说）。

    TOOLFACE-SHARD4（业主 2026-11-22 三段格式）：三段各有字数上限（`summary` < 100），
    所以这一句只留「怎么填」；「不要求 E 先签成穷举」那半句与逐格判据仍在同族的
    `lean_file` / `numeric_evidence` / `exhaustion_note` 参数说明里（字数不限的那一面），
    判据 `tests/test_doc_write_mapping_declaration_matches_papermapping.py` 的 D7 读它。
    """
    got = MAPPING_DECLARATION_FACTS if facts is None else facts
    return f"凭据：证明栏有程序就填那份 `{got['credential_program_suffix']}`"


def _duty_sentence(facts: Mapping[str, Any] | None = None) -> str:
    """附加义务那一句：只压在哪几类行上（压哪几格见 `rows` 的参数说明）。

    TOOLFACE-SHARD4：原来这半句把四格（`numeric_evidence` / `exhaustion_note` /
    索引四格 / 正文指回 E）与定理类行名单一起摊在 `summary` 里，30+ 字只够讲清
    「哪几格」；段落有上限之后，逐格义务留在 `numeric_evidence` / `exhaustion_note`
    的参数说明（`_MAPPING_ROW_PARAMS`）与 `returns` 里，这里只回答「压在哪几类行」。
    定理类行的四个 kind 名单（事实源 `additional_duty_kinds`）也只住在那一面 ——
    摘要在 100 字以内，名单摊进来就顶破上限。
    """
    # 签名保留 `facts`：判据 D8/D9 拿事实源的变异版本重渲染，同一件事只有一处口径。
    got = MAPPING_DECLARATION_FACTS if facts is None else facts
    if not got.get("additional_duty_kinds"):
        raise ValueError("事实源缺 additional_duty_kinds：附加义务压哪几类行没有来源")
    return "附加义务只压定理类行"


def _file_tier_lines(facts: Mapping[str, Any] | None = None) -> str:
    """`file` 的逐档落点（详版；进 `rows.file` 的参数说明，字数不限）。"""
    got = MAPPING_DECLARATION_FACTS if facts is None else facts
    tiers = got["file_tiers"]
    body = "；".join(line for _, line in tiers)
    return f"`file` 有{_NUM_CN[len(tiers)]}种落点：{body}"


def _file_tiers_sentence(facts: Mapping[str, Any] | None = None) -> str:
    """`file` 的落点那一句（摘要版：档数按事实条数现算，明细见 rows.file）。

    TOOLFACE-SHARD4：逐档原文（`理论定理行写论文包内的相对路径` 那三句）住
    :func:`_file_tier_lines`（进参数说明）；`summary` 只留「按行档位分几档」。
    判据 D10 逐句仍读 `rows.file` 的说明，D11 读这一句在不在 `summary` 里。
    """
    got = MAPPING_DECLARATION_FACTS if facts is None else facts
    tiers = got["file_tiers"]
    return f"`file` 落点按行档位分{_NUM_CN[len(tiers)]}档"


def _empty_cells_sentence(facts: Mapping[str, Any] | None = None) -> str:
    """`cells` 里空串的几种含义（种数按事实条数现算）。"""
    got = MAPPING_DECLARATION_FACTS if facts is None else facts
    meanings = got["empty_cell_meanings"]
    body = "，或".join(line for _, line in meanings)
    return f"空串有{_NUM_CN[len(meanings)]}种含义：{body}"


def _mapping_declaration_texts(
        facts: Mapping[str, Any] | None = None) -> dict[str, str]:
    """`doc.write_mapping` / `doc.mapping_cells` 的声明文案 —— 唯一渲染入口。

    注册（`register`）与判据读的是同一份输出：改声明只能改
    :data:`MAPPING_DECLARATION_FACTS`，不能在这儿另写一份字面量。
    """
    got = MAPPING_DECLARATION_FACTS if facts is None else facts
    suffix = str(got["credential_program_suffix"])
    kinds = " / ".join(got["additional_duty_kinds"])
    signature = _signature_clause(got)
    credential = _credential_sentence(got)
    duty = _duty_sentence(got)
    tier_lines = _file_tier_lines(got)
    tiers = _file_tiers_sentence(got)
    empty = _empty_cells_sentence(got)
    blank_rule = ("通道为空（证明栏 ① 段既没有程序也没有 Lean 源码）时两格必须留空，"
                  "填了受控拒绝"
                  if got["empty_channel_requires_blank"] else
                  "通道为空时两格可以填")
    return {
        # TOOLFACE-SHARD4（业主 2026-11-22 三段格式）：`summary` 有 100 字上限，所以
        # 原来那句「先写表、再写正文、最后 paper_compile；md 与附录由 json 渲染，别手写」
        # 里的实现（三份产物由 json 渲染出来）搬进这份 docstring；模型面只留三段：
        # 能力（写哪三份、md/附录别手写）+ 凭据怎么填 + 附加义务压哪几类行 + `file`
        # 分几档。逐档明细与逐格义务在下面 `file` / `lean_file` / `numeric_evidence` /
        # `exhaustion_note` 的参数说明里（参数说明不属于三段，字数不限）。
        "summary": (
            "写论文对应表三份（out/package 的 json、md、附录），md 与附录别手写。"
            + credential + "。" + duty + "。" + tiers
        ),
        "file": ("该条完整证明/实验所在的文件。" + tier_lines
                 + "。**定义行（`kind=\"definition\"`）没有证明稿**，这一格可以省略"
                   "（其余行必填）—— 定义正文在台账那一行的 `statement_full` 里，"
                   "由 `ledger_id` 追"),
        "path_order": (
            "这一篇按 C 的哪一条路径行文：把 C 报告里 `payload.order` 那串节点"
            "（`stmt:…` / `lit:…` / `exp:…`）**原样**抄进来（不重排、不去重）。"
            "表里写了它 ⇒ 读侧去台账 `analysis_reports` 里找 `order` 逐字相同的那一份"
            "`proof_chain` 报告，并核「每一行都在那条路径上 / C 的每个节点都有一行 / "
            "同一章里的先后与路径一致 / 按 `章.序` 编的号确实随正文递增」；"
            "不给 ⇒ 顺序那一问 `checked=False`（**没查成**，不是「顺序没问题」）。"
            "章可以自己分、章序可以重排，但章内顺序必须与路径一致"),
        "lean_file": (
            "机器核验凭据（这一格说的是「这条命题是百分百真的」），按证明通道填："
            "numeric（证明栏第 ① 段是程序）以及例子/实验（证明栏第 ① 段是程序，"
            f"{signature}）都填那份 `{suffix}` 程序（相对仓库根，必须与证明栏同一份）；"
            "formal 填那份 `.lean`（项目根相对路径，如 code/formal/000004.lean；"
            "包内写法 formal/000004.lean 也认）；" + blank_rule
            + " —— 那时填了就是无依据的声称（没有通道就没有凭据，受控拒绝）"
        ),
        "numeric_evidence": (
            "这条定理压着的 E 那条穷举读数（exp:NNNNNN）。只定理类行（" + kinds
            + "）在证明栏是程序时必填 —— 例子/实验不承担这一格（它们的凭据是证明栏"
            f"第 ① 段那份 `{suffix}`）；通道为空时不许填（那是在自称有数值证据、"
            "却没有数值证明通道）"
        ),
        "exhaustion_note": (
            "E 写的那两块（程序设计思路 / 穷举论证）与运行环境落在哪一份读数里"
            "（相对仓库根，如 out/experiments/000000/exhaustion.md）；只定理类行（"
            + kinds + "）在证明栏是程序时必填 —— 例子/实验不承担这一格；"
            "通道为空时同样不许填"
        ),
        "returns": (
            "{'project','json','md','appendix','rows','state','md_state',"
            "'appendix_state','lean_state','lean','warnings','problems','reason','order'}；"
            "state ∈ pass（三份与正文逐一对上）/ fail（写出了，但逐条 problems）/ "
            "unknown（没有正文，表没有可对的东西）；"
            "order = 顺序那一轴（2026-11-26）：checked / dag（依赖 DAG 拓扑序：看过几条边）"
            "/ path（编号按 C 的路径：哪一份报告、几个节点、几章、编号覆盖几行）/ why；"
            "`checked=False` 是**没查成**（C 的报告没读成、或表里没给 `path_order`）—— "
            "不是「顺序没问题」；"
            "只定理类行（" + kinds + "，且证明栏是程序）另写 `numeric_evidence` / "
            "`exhaustion_note` 与索引四格：缺程序路径 / 缺 E 的读数编号 / 缺两块读数 / "
            "正文那一段指不回 E，都会进 problems 并让 state 落到 fail"
            "（工具随之 ok=False）；"
            "lean_state ∈ off（没开 Lean；凭据格仍按这条命题的证明通道判 —— "
            + blank_rule + "，numeric 通道仍要证明栏第 ① 段那份 `.py`）/ "
            "on（开关开着且有 Lean 产物 —— 这只是读数，不是「必须填」的理由：凭据格"
            "仍按通道判）/ "
            "on_no_artifact（开关开着而一个 Lean 产物都没有，见 warnings）；"
            "json / md / appendix 是三个落点的绝对路径；"
            # 2026-10-28 成文门（业主口径「G 只能用研究产出」）：失败要多两格 ——
            # `research_base` 是那条读数的全文（三态 + 逐格计数 + 缺哪一格），
            # `next_steps` 是"怎么补 / 怎么上报"的人话清单。
            "失败：ok=False + kind=mapping_unresolvable（行读不懂，一行都没写）/ "
            "mapping_empty（给了一张空表）/ mapping_not_clean（写了，但现读判不过）/ "
            "io_error（写盘失败）/ bad_project（项目根不在工作区里）/ "
            "no_evidence_chain（研究成果不足，**一个字节都没写**）/ "
            "ledger_unreadable（台账读不到 ⇒ 没查成）—— 后两档另带 "
            "research_base（那份读数的全文：三态 state、逐格计数、缺哪一格，"
            "字段名只有一处真身，见 researchbase.research_base）"
            "与 next_steps（人话清单，含「扩大研究面」与「不许杜撰」）；"
            # GHV8-EDGE-1（2026-11-28）：补插 `\input` 之前核正文那一档 —— 与 `fs.write` /
            # `fs.edit` / `fs.move` 同一个判据、同一份拒信形状（`paper_body_refusal_result`）。
            "dangling_citation / proof_evidence_not_found / body_citations_missing"
            "（补插附录那一行之前核正文：引用存不存在、证据锚、反真空；**三份与正文"
            "一个字节都没写**，另带 citations / missing / problems / anti_vacuum）"
        ),
        "mapping_cells_returns": (
            "{'ok','cells','sources','problems','channel','checked','load_bearing_gaps',"
            "'evidence_status','note'}；"
            "note = 这一次只取承重缺口表时的说明（不给 statement_id / claim_key）；"
            "cells 的键 = file / lean_file / lean_target / numeric_evidence / "
            "exhaustion_note / evidence_kind / evidence_path / evidence_sha256 / "
            "v_signature（只给拿得到的格；" + empty + "）；"
            "load_bearing_gaps = 本项目「论文里哪些承重命题没有自己的证明稿 / 签」那张表"
            "（不给 statement_id 时只交它；取数链是 stmt → statements.manuscripts → "
            "盘上文件存在性 → reviewed 那一格的签读数，三态 checked/gaps/unreadable）；"
            "evidence_status = 这一条命题某一号证明的「稿 / 正文 / 签」是否同版"
            "（checked / statement_id / proof_no / same_version / state / two_pointer / "
            "canonical / manuscript / unsigned / review / why，同一份读数的两版各自带 "
            "review_standing；认对应表那一行之前就取，所以这一条还没有行时也看得到）；"
            "sources[格] 指回「哪张表哪一行哪一格」或「现算」（`evidence_sha256` / "
            "`v_signature.sha256` 都是现算的正文 sha256，不抄表里旧值）；"
            "problems = [{'cell','why'}]（cell='*' 是整表/整行那一档，why 是判据原话："
            "读不到 / 没签 / sha 不符 / 表里没有这一行）；"
            "channel ∈ numeric / formal / ''（`numericproof.proof_channel`）；"
            "checked=False = 没查成（不是「这一行齐了」）；"
            "失败：ok=False + kind=mapping_cells_incomplete（逐格读数仍在 cells / problems "
            "里）/ bad_project（项目根不在工作区里）"
        ),
    }


#: `doc.mapping_cells` 的工具面摘要（唯一渲染处；`summary` 有 100 字上限）。
#:
#: 只留「做什么 + 自有证明行那四格归谁填」：逐格来源与空串含义仍在 `returns` 与参数说明
#: （字数不限的那一面）。引用 `papermapping.OWN_PROOF_CELLS_NOTE` 而不是另写一句 ——
#: 教法与写侧必须是同一句话（修前这里/运行时各说一套：工具面对非数值定理行说"索引四格
#: 不适用"，写侧却已 `fill_evidence_cells` 现读现填）。
def _mapping_cells_summary() -> str:
    return ("取对应表那一行该填的每一格（值 + 每格来源 + 逐格问题）；先调它，"
            + PM.OWN_PROOF_CELLS_NOTE)


#: 声明文案的导入期快照：`_MAPPING_ROW_PARAMS` 的四个描述从它取。
#: 写成模块级常量（而不是把 `_MAPPING_ROW_PARAMS` 做成函数）是因为
#: `capabilities._resolve_const` 按源码 AST 解析嵌套的 `items` 常量 —— 函数调用会让
#: 两层参数对账读不到 `items.type` / `items.required`（`tests/test_two_layer_constraints_*`）。
_MAPPING_DECLARATION_TEXTS: dict[str, str] = _mapping_declaration_texts()

#: 对应表一行的必填字段（与 `papermapping.required_fields_for_kind` 同源：那边的 schema 也不
#: 在这里另写一份）。行的解析与校验一律走 `papermapping.parse_rows`。
#: 四个描述由 :func:`_mapping_declaration_texts` 从 :data:`MAPPING_DECLARATION_FACTS` 渲染。
#:
#: 2026-11-26（GMAP）：`required` 从六格减到五格 —— `file` 变成**按 kind 条件必填**
#: （`kind="definition"` 的定义行没有证明稿）。为什么不能留在 `required` 里：JSON-Schema
#: 的 `required` 只认"键在不在"，把定义行逼着写一个空 `file` 等于把"没有稿"和"稿在空串里"
#: 混成一件事。`papermapping` 的读侧按 `NO_MANUSCRIPT_KINDS` 判，两边同一条口径
#: （`tests/test_g_mapping_rows_declare_the_papermapping_cells.py` 的 ③ 逐条对拍）。
_MAPPING_ROW_PARAMS: dict[str, Any] = {
    "type": "object",
    "properties": {
        "kind": {"type": "string", "enum": list(PM.ENV_KINDS),
                 "description": "正文里的环境种类（与那个 \\begin{...} 一致）。"
                                "定义（definition）也占一行：它没有证明稿，但必须有 ledger_id"},
        "label": {"type": "string",
                  "description": "正文里 \\label{...} 的值（不带花括号）。进了正文要按路径"
                                 "重新编号（如 definition:1.1 / theorem:3.1）"},
        "env_no": {"type": "integer", "minimum": 0,
                   "description": "正文里第几个该环境（按类计数，1 起）；"
                                  "被引、**未印成环境**的 `exp:` / `lit:` 行写 0"
                                  "（0 只对这一档合法：定理类必须真的印在正文里）"},
        "ledger_id": {"type": "string",
                      "description": "stmt:NNNNNN / exp:NNNNNN / lit:NNNNNN；多证明带 #pN"
                                     "（stmt:000004#p2）"},
        "proof_no": {"type": "integer", "minimum": 1,
                     "description": "第几号证明：1 = canonical（行上的 proof_text）"},
        "file": {"type": "string",
                 "description": _MAPPING_DECLARATION_TEXTS["file"]},
        "lean_file": {"type": "string",
                      "description": _MAPPING_DECLARATION_TEXTS["lean_file"]},
        "lean_target": {"type": "string",
                        "description": "那份源码里哪个声明验了它（写源码里字面出现的名字，"
                                       "如 FreeGroupFactor.isII1；不是正文里的 LaTeX label）。"
                                       "只有 formal 通道写它；numeric 通道必须留空 —— "
                                       "数值程序没有 Lean 声明名，填了反受控拒绝"},
        "page_or_section": {"type": "string", "description": "给人看的定位（可缺省）"},
        "citation_loc": {"type": "object",
                         "description": "引文的本地位置 "
                                        "{file, page_range|line_range|char_range}"},
        "citation_loc_reason": {"type": "string",
                                "description": "不给 citation_loc 时那句理由"},
        # 数值实验定理那两格（业主 2026-10-23，E-1）：与 `papermapping.Row` 同一份口径，
        # 条件必填（定理类行、且那条命题的证明栏是程序）由读侧判，不在这里进 `required`。
        "numeric_evidence": {"type": "string",
                             "description": _MAPPING_DECLARATION_TEXTS["numeric_evidence"]},
        "exhaustion_note": {"type": "string",
                            "description": _MAPPING_DECLARATION_TEXTS["exhaustion_note"]},
        # 索引四格（D-34）：D 的报告是目录，B 顺着它去取正文（F 的证明 / E 的报告）。
        # 名字与列义只有一份（`numericproof.INDEX_*`），这里只是把形状告诉模型。
        "evidence_kind": {"type": "string", "enum": list(NP.INDEX_KINDS),
                          "description": "这一行的正文是哪一本：proof（F 的证明）/ "
                                         "report（E 的报告）。数值实验定理那一行填 report"},
        "evidence_path": {"type": "string",
                          "description": "正文在仓库里的相对路径（如 "
                                         "out/experiments/000000/exhaustion.md）"},
        "evidence_sha256": {"type": "string",
                            "description": "那份文件字节的 sha256"
                                           "（不是文本归一化之后的）"},
        "v_signature": {"type": "object",
                        "description": "{verdict, sha256}：V 的结论与它签的那一份的 "
                                       "sha256"},
    },
    # 五格无条件必填（`papermapping.ROW_FIELDS`）；`file` 按 kind 条件必填 —— 定义行
    # （`NO_MANUSCRIPT_KINDS`）没有证明稿。字面量是刻意的：`capabilities` 的 AST 解析
    # 只认字面量（`_MAPPING_ROW_PARAMS` 是嵌套常量），换成一函数调用会让两层对账读不到。
    "required": ["kind", "label", "env_no", "ledger_id", "proof_no"],
}


def _workspace_rel(base: Path, path: Path) -> str:
    """`path` 相对工作区根的那一串（一律 `/` 分隔；跑不出去就退回绝对形态）。

    与 `fs_tools._rel` 同一个口径：拒信里那份路径必须和 `fs.write` / `fs.edit` /
    `fs.move` 说出来的**同一个字符串**，否则模型拿两条拒信对不上号。
    """
    try:
        return path.resolve().relative_to(Path(base).resolve()).as_posix()
    except (ValueError, OSError):
        return path.as_posix()


def _mapping_body_refusal(store: Any, workspace: Path | None, root: Path,
                          parsed: Sequence[Any]) -> Any:
    """`doc.write_mapping` 补插正文之前的那一道正文核（GHV8-EDGE-1，2026-11-28）。

    `doc.write_mapping` → `papermapping.write_package` → `write_appendix` 里那条
    `tex.write_bytes`（补一行 `\\input{mapping-appendix}`）与 `fs.write` / `fs.edit` /
    `fs.move` 落的是同一个文件。此前它不经 `fs_tools`，所以那道闸对它真空
    （复算：`temp/fixghv8edge/before-probe.txt` E1 / E2 —— 同一个工作区里 `fs.write`
    拒 `body_citations_missing` / `dangling_citation`，这条写口照样改掉正文的字节）。

    位置在 `write_package` 之前：拒的时候一个字节都没写（`MAPPING.json` / `MAPPING.md` /
    附录 / 正文都还没落）。判据不在这里重写 —— 交 `paper_body_gate`，与那三条 `fs.*`
    写口同一个函数、同一份拒信形状（`paper_body_refusal_result`）。

    两处"不判"，都是三态而不是放行：

    - 正文里已经有 `\\input{mapping-appendix}` ⇒ 这一次调用根本不写正文（
      `papermapping.appendix_input_patch` 返回 `None`），没有写口要守；
    - 没有 store ⇒ 闸自己 `checked=False`（与 `_paper_writing_refusal` 的 no-store 边界
      同一条：没有台账就不叫"核对过"），`paper_body_refusal_result` 不拒。
    """
    tex_path = PM.package_dir(root) / PC.TEX_NAME
    if not tex_path.is_file():
        return None
    try:
        prior = tex_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        # 读不出来 ⇒ 这一次的补插本来也走不到 `tex.write_bytes`（`write_appendix` 读它
        # 时会是同一个错误）。这不是"没查成"该由本闸报的事：让写口自己如实报那一句。
        return None
    after = PM.appendix_input_patch(prior)
    if after is None:
        return None
    base = Path(workspace) if workspace is not None else Path(root)
    rel = _workspace_rel(base, tex_path)
    got = paper_body_gate(
        getattr(store, "rows", None), root=base, tex=after, rel=rel,
        package_dir=PM.package_dir(root),
        prior=prior, origin=BODY_ORIGIN_FRAMEWORK_APPENDIX,
        # 这一次调用将要写进表里的行数：`write_package` 的顺序是 json → md → 附录 →
        # 正文，所以正文落盘那一刻表里确实已经有这几行。
        mapping_rows=len(parsed))
    return paper_body_refusal_result(got, rel)


def _doc_write_mapping(workspace: Path | None, project: str,
                       rows: Sequence[Mapping[str, Any]], *,
                       path_order: Sequence[Any] | None = None,
                       store: Any = None) -> Any:
    """`doc.write_mapping`：把对应表交给 `papermapping.write_package`（唯一写口）。

    三份产物（`MAPPING.json` / `MAPPING.md` / `mapping-appendix.tex`，外加正文里那一行
    `\\input`）全部由 `write_package` 从同一批行渲染 —— 这一层不自己拼任何一段文本。
    手抄 md 或附录就是第二份渲染口径，而判据要的是"与渲染器逐字相同"
    （`md_drifted` / `mapping_paper_mismatch`）。

    行的形状也走读侧同一份判据（`papermapping.parse_rows`）：坏行逐条带回、一行都不写。
    半张表比没有表更坏 —— 它会让人以为"表交过了"。

    ## 成文门（业主 2026-10-28 口径，判据 `tests/test_g_cannot_write_a_paper_on_an_empty_research_base.py`）

    业主逐字：「G写论文时能依赖的只有系统侧的研究成果（B侧原文或B侧有引用记录的其它角色的
    手稿与参考文献），总之G写论文只能用研究产出，如果产出不足不可杜撰，应上报父代理要求
    扩大研究面。」

    这条写在这里而不是提示词里，是因为真机上模型读了"落定才成文"照写不误
    （`projects/paper-rewrite-78-backup`：`statements 0 / relations 0 / documents 0` 的那一步
    写出了 57KB 正文）。`researchbase.research_base` 是那条口径的唯一读数，本函数是它唯一的
    闸门：产出不足 ⇒ 一个字节都不写，并把"怎么补、怎么上报"逐条交回去。
    """
    root = _paper_root(workspace, project)
    if not isinstance(root, Path):
        return root
    # ---- 成文门：先问"有没有可依赖的研究成果"，再谈表。
    from .. import researchbase as RB

    # K10：凭据面按这张表自己点到的命题读（`rows[].ledger_id` 的 `stmt:`），
    # 不再读工作区全局读数（别人的签不替我背书，别人的稿也不拦我）。
    _scope: list[str] = []
    _scoped = False
    for _row in (rows or ()):
        if not isinstance(_row, Mapping):
            continue
        _text = str(_row.get("ledger_id") or "").strip()
        if not _text.startswith("stmt:"):
            continue
        _scoped = True
        _sid = _text[len("stmt:"):].split("#", 1)[0].strip()
        if _sid and _sid not in _scope:
            _scope.append(_sid)
    base = RB.research_base(store, statements=(_scope if _scoped else None))
    state = str(base.get("state") or "")
    if state != "ready":
        if state == "unreadable":
            return fail(
                f"{base.get('reason')} ⇒ 成文**没查成**（不是「研究成果够用」，"
                "也不是「没有成果」）：修好台账再来，表一个字节都没写",
                kind="ledger_unreadable", written=False, research_base=base,
                next_steps=list(base.get("next_steps") or []))
        return fail(
            f"研究成果不足以成文：{base.get('reason')}。"
            "按业主 2026-10-28 的口径，**不许杜撰**，也不许拿工作区那份原稿 / A 的元数据行凑；"
            "按 next_steps 补齐（或上报父代理要求扩大研究面）之后再回来写表 —— 表一个字节都没写",
            kind="no_evidence_chain", written=False, research_base=base,
            next_steps=list(base.get("next_steps") or []))
    payload = {"rows": [dict(r) for r in (rows or [])]}
    parsed, problems = PM.parse_rows(payload)
    if problems:
        return fail(f"对应表有 {len(problems)} 处读不懂 ⇒ 没有写盘（逐条见 problems）",
                    kind="mapping_unresolvable", written=False, problems=problems)
    if not parsed:
        return fail("对应表是空的 ⇒ 没有写盘（正文里每个定理类环境都该有一行）",
                    kind="mapping_empty", written=False)
    # ---- 正文引用/证据锚（GHV8-EDGE-1，2026-11-28）：这条写口也补插一行 `\input` 到正文，
    # 与 `fs.write` / `fs.edit` / `fs.move` 同一道判据、同一份拒信形状；位置在 `write_package`
    # 之前 ⇒ 拒的时候三份与正文一个字节都没写。框架自己补的那一行不算"正文缺引用"
    # （见 `_mapping_body_refusal` / `paper_body_gate` 的 `framework_insert`）。
    body = _mapping_body_refusal(store, workspace, root, parsed)
    if body is not None:
        return body
    try:
        # `workspace_root=workspace`：台账（`data/`）在工作区那一层，而论文包挂在项目
        # 子目录下 —— D-69 那两格（`ledger_kind` / `reviewed`）要按台账现读现填，
        # 指错一层就会全表印成"未读到"。判据读数那一侧用的是同一个 `workspace`
        # （见下面 `mapping_reading(workspace_root=workspace)`）。
        json_path, md_path, frag = PM.write_package(root, parsed, workspace_root=workspace,
                                                    path_order=path_order)
    except OSError as exc:
        return fail(f"写论文包失败：{type(exc).__name__}: {exc}",
                    kind="io_error", written=False)
    # ---- 两份人读交付表：同一处落盘（2026-12-02，R1/R2）。
    # `closing.land_human_readables` 是唯一写口：
    #   ① LIT.md 从 `literature` 逐行渲染（生产者是框架，不是 M 手抄）；
    #   ② ACCEPTANCE.md 上那几格统计数字按台账现算（台账读不到写「没查成」）。
    # 它**不**新增返回键（读数并入既有的 `warnings` / `reason`）—— 新增顶层键会让
    # `returns=` 与工具面 golden 一起改，而这不是本笔的主题。
    _human: dict[str, Any] = {"checked": False, "why": "没有 store ⇒ 两份表都没落成"}
    if store is not None:
        try:
            from .. import closing as _CL

            _human = _CL.land_human_readables(store, project_dir=str(root))
        except Exception as exc:  # noqa: BLE001 —— 表没落成不许带走论文包
            _human = {"checked": False,
                      "why": f"两份人读表没落成（{type(exc).__name__}: {exc}）"}
    _lit = dict(_human.get("lit_md") or {})
    _acc = dict(_human.get("acceptance_numbers") or {})
    # 写完立刻按读侧那份判据读一遍：三份在不在、与正文对不对得上，都由它回答
    # （工具这一层不另立一套"写成功了"的说辞）。
    reading = PM.mapping_reading(root, workspace_root=workspace)
    state = str(reading.get("state") or "")
    body = {
        "project": str(root), "json": str(json_path), "md": str(md_path),
        "appendix": str(frag), "rows": len(parsed), "state": state,
        "md_state": str(reading.get("md_state") or ""),
        "appendix_state": str(reading.get("appendix_state") or ""),
        # Lean 那两格的读数（业主 2026-10-22 追加）：`lean_state` 把"没开 Lean"与
        # "开关开着却没有产物"分成两档，`warnings` 里是只进读数、不拦门的那一档。
        "lean_state": str(reading.get("lean_state") or ""),
        "lean": dict(reading.get("lean") or {}),
        "warnings": list(reading.get("warnings") or []),
        "problems": list(reading.get("problems") or []),
        "reason": str(reading.get("reason") or ""),
        # 顺序那一轴（2026-11-26 GMAP）：`checked=False` = 没查成（不是"顺序没问题"）。
        "order": dict(reading.get("order") or {}),
    }
    body["warnings"].append(f"LIT.md（框架从 `literature` 现算）：{_lit.get('why') or '没查成'}")
    if _acc.get("changed") or not _acc.get("checked"):
        body["warnings"].append(
            f"ACCEPTANCE.md 数字按台账对齐：{_acc.get('why') or '没查成'}")
    body["reason"] = (body["reason"] + "；" if body["reason"] else "") + (
        f"LIT.md：{_lit.get('why') or '没查成'}")
    if state != "pass":
        return fail(f"三份写出了，但这张表现在读不过（{state}）：{body['reason']}",
                    kind="mapping_not_clean", written=True, **body)
    return ok({
        "project": body["project"], "json": body["json"], "md": body["md"],
        "appendix": body["appendix"], "rows": body["rows"],
        "state": body["state"], "md_state": body["md_state"],
        "appendix_state": body["appendix_state"],
        "lean_state": body["lean_state"], "lean": body["lean"],
        "warnings": body["warnings"],
        "problems": body["problems"], "reason": body["reason"],
        "order": body["order"],
    })


def _doc_mapping_cells(workspace: Path | None, project: str, statement_id: str = "",
                      claim_key: str = "", proof_no: int | None = None) -> Any:
    """`doc.mapping_cells`：按命题号取对应表那一行该填的每一格（只读，不写盘）。

    业主 2026-11-04 的裁定：「如果数据位置都知道，要给 G 开发辅助工具直接拿到」。
    判据一条都不在这里：通道 / 该填哪几格 / 逐格问题全部由 `papermapping.mapping_cells`
    转给既有判据（`numericproof.proof_channel` → `formal_slot`、`papermapping._lean_problems`、
    `numerictheorem.evidence_index_problems`）。这一层只做两件事：把 `project` 解析成
    工作区内一个真实目录（与 `doc.write_mapping` 同一个守卫），以及把读数的 `ok` 翻成
    工具层的 `ok`（失败时逐格读数照样带回去 —— 它是"怎么补"的唯一清单）。
    """
    root = _paper_root(workspace, project)
    if not isinstance(root, Path):
        return root
    got = PM.mapping_cells(root, workspace_root=workspace,
                           statement_id=statement_id or "",
                           claim_key=claim_key or "",
                           proof_no=proof_no)
    if got.get("ok"):
        return ok(got)
    return fail(
        "这一行还有 {} 处没取到 / 没过判据（逐条见 problems；`cells` 里是现算出来的格，"
        "没列出来的格就是拿不到）".format(len(got.get("problems") or [])),
        kind="mapping_cells_incomplete",
        cells=dict(got.get("cells") or {}),
        sources=dict(got.get("sources") or {}),
        problems=list(got.get("problems") or []),
        channel=str(got.get("channel") or ""),
        checked=bool(got.get("checked")),
        load_bearing_gaps=dict(got.get("load_bearing_gaps") or {}),
    )


def _doc_proof_manuscripts_table(workspace: Path | None, project: str, *,
                                 language: str | None = None,
                                 lean_enabled: bool | None = None) -> Any:
    """`doc.proof_manuscripts_table`：从台账生成「Proof manuscripts」三列表并把正文换成 `\\input`。

    唯一写口是 `papermapping.write_proof_manuscripts` —— 表从 `statements` 台账 +
    `MAPPING.json` 的 `label → ledger_id` 现读现渲染，正文里那一节手写表（标题 + 表格）
    换成一行 `\\input{proof-manuscripts}`。这一层不拼任何一段 tex。

    三态照 `write_proof_manuscripts` 的读数：`pass` / `incomplete`（表写了，但有些行
    被逐条点名：台账没有那一行、没有 `manuscripts`、稿不在盘上、正文找不到落点）/
    `unreadable`（main.tex / MAPPING.json / statements 读不到 ⇒ 一个字节都不写，
    因为空表会被读成「这篇论文没有结果」）。

    `lean_enabled` 收进来只为与 `render_appendix` 的调用口径一致：这张三列的表没有
    Lean 那一格，开关不改表的内容（读数里原样带回，别把它读成「Lean 参与了这张表」）。
    """
    root = _paper_root(workspace, project)
    if not isinstance(root, Path):
        return root
    try:
        out = PM.write_proof_manuscripts(root, workspace_root=workspace, language=language)
    except OSError as exc:
        return fail(f"写论文包失败：{type(exc).__name__}: {exc}",
                    kind="io_error", written=False)
    problems = list(out.get("problems") or [])
    body = {
        "project": str(root),
        "state": str(out.get("state") or ""),
        "rows": len(out.get("rows") or ()),
        "file": str(out.get("file") or ""),
        "main": str(out.get("main") or ""),
        "written": bool(out.get("written")),
        "body_action": str(out.get("body_action") or ""),
        "body_changed": bool(out.get("body_changed")),
        "problems": problems,
        "missing": [p for p in problems
                    if str(p.get("kind") or "").startswith("proof_table_")],
        "why": str(out.get("why") or ""),
        "lean_enabled": (PM.lean_switch()[0] if lean_enabled is None
                         else bool(lean_enabled)),
        "input": PM.PROOF_MANUSCRIPTS_INPUT,
    }
    if str(out.get("state")) == "unreadable":
        return fail(str(out.get("why") or "台账 / 正文读不到 ⇒ 这张表没有生成"),
                    kind="ledger_unreadable", **body)
    return ok(body)


def _register_paper_tools(registry: ToolRegistry, *, workspace: Path | None,
                          store: Any = None) -> None:
    """把论文这一层的三条工具注册进 G 的工具面。

    一条工具、一件事：`doc.paper_compile`。它 `declared_external="exec"` 是刻意的 ——
    它真的起 LaTeX 引擎（`pdflatex` / `xelatex` / `lualatex` 取第一个在 PATH 上的），
    所以执行面必须如实声明；声明成 `none` 等于说"这条工具不执行任何东西"。

    `doc.write_mapping` 是"先有对应表，再写正文"那条顺序的写入口（业主 2026-10-22）：
    `papermapping` 的三份产物此前没有任何调用方，而判据要求 md 与附录与渲染器逐字相同
    ⇒ 手抄不可达。它只写 `out/package/` 下的三份（`write_local`），不起子进程。

    `doc.mapping_cells`（业主 2026-11-04）是那三份的读侧：G 不必再从台账里翻
    "这一行该填什么"，直接调它取逐格的值、逐格来源与逐格问题。`side_effect="read"`、
    `declared_external="none"`：它一个字节都不写、不碰外部。
    """
    registry.register(
        ToolSpec(
            name="doc.mapping_cells",
            summary=_mapping_cells_summary(),
            params={
                "type": "object",
                "properties": {
                    "project": {"type": "string", "minLength": 1, "maxLength": 300},
                    "statement_id": {
                        "type": "string",
                        "description": "命题号：`000004` 或 `stmt:000004`（也可写 "
                                       "`stmt:000004#p2` 指名第几条证明）",
                    },
                    "claim_key": {
                        "type": "string",
                        "description": "台账 `experiments.claim_key`：不给 statement_id 时用它"
                                       "反查命题号（它指到唯一一条命题号时才认）",
                    },
                    "proof_no": {"type": "integer", "minimum": 1,
                                 "description": "第几号证明（1 = canonical；缺省按 "
                                                "statement_id 里的 #pN，再缺省 1）"},
                },
                "required": ["project"],
                "additionalProperties": False,
            },
            handler=lambda project, statement_id="", claim_key="", proof_no=None:
                _doc_mapping_cells(workspace, project, statement_id=statement_id,
                                   claim_key=claim_key, proof_no=proof_no),
            side_effect="read",
            declared_external="none",
            roles=("G",),
            scenario="写对应表之前，先按命题号把这一行的格取回来",
            example="按命题号取一行；拿不到的格会在 problems 里点名",
            example_code='doc.mapping_cells(project="projects/p1", statement_id="000004")',
            returns=_mapping_declaration_texts()["mapping_cells_returns"],
            tags=("document", "paper", "mapping", "read"),
        )
    )
    registry.register(
        ToolSpec(
            name="doc.proof_manuscripts_table",
            summary="从台账生成附录「Proof manuscripts」三列表（第三列是完整相对路径），"
                    "并把正文里手写的那张表换成 \\input{proof-manuscripts}",
            params={
                "type": "object",
                "properties": {
                    "project": {"type": "string", "minLength": 1, "maxLength": 300},
                    "language": {"type": "string", "enum": list(PM.PAPER_LANGUAGES),
                                 "description": "表头 / 说明段用哪种语言；缺省按正文语言"},
                    "lean_enabled": {"type": "boolean",
                                     "description": "与 `doc.write_mapping` 的 Lean 开关同口径；"
                                                    "这张三列的表没有 Lean 那一格，它不改表的内容"},
                },
                "required": ["project"],
                "additionalProperties": False,
            },
            handler=lambda project, language=None, lean_enabled=None:
                _doc_proof_manuscripts_table(workspace, project, language=language,
                                             lean_enabled=lean_enabled),
            side_effect="write_local",
            declared_external="none",
            roles=("G",),
            scenario="正文写完之后，要生成附录里那张「结果 → 证明稿」的对应表时",
            example="先在正文只写 \\input{proof-manuscripts}（或让工具换掉手写表），再调它；"
                    "返回行数、落点、正文动作与逐条点名的缺行",
            example_code='doc.proof_manuscripts_table(project="projects/p1")',
            returns=(
                "{'project','state','rows','file','main','written','body_action','body_changed',"
                "'problems','missing','why','lean_enabled','input'}；"
                "state ∈ pass（每行都指到台账的完整相对路径）/ "
                "incomplete（表已写，但 `missing` / `problems` 逐条点名：台账没有这一行、"
                "没有 manuscript、稿不在盘上、正文找不到落点）/ "
                "unreadable（main.tex / MAPPING.json / statements 读不到 ⇒ 一个字节没写，"
                "空表不许读成「这篇论文没有结果」）；"
                "body_action ∈ present / replaced / inserted / no_anchor / unchanged；"
                "失败：ok=False + kind=ledger_unreadable / io_error"
            ),
            tags=("document", "paper", "appendix", "write"),
        )
    )
    registry.register(
        ToolSpec(
            name="doc.paper_compile",
            summary="把 out/package/main.tex 编成 main.pdf 并留回执；只编译，不写正文",
            params={
                "type": "object",
                "properties": {
                    "project": {"type": "string", "minLength": 1, "maxLength": 300},
                    "timeout_sec": {"type": "number", "minimum": 1, "maximum": 7200},
                },
                "required": ["project"],
                "additionalProperties": False,
            },
            handler=lambda project, timeout_sec=1800.0: _paper_compile(
                workspace, project, timeout_sec, store=store),
            side_effect="write_local",
            declared_external="exec",
            roles=("G",),
            scenario="论文正文写完之后要出 PDF 时",
            example="编译一份论文包；返回页数、引擎退出码与回执路径",
            example_code='doc.paper_compile(project="projects/p1")',
            returns=(
                "{'tri','ok','reason','tex','pdf','engine','exit_codes','runs','pages',"
                "'pdf_bytes','receipt_path','pdf_fresh','engine_stderr_tail',"
                "'engine_stdout_tail','problems','compile_log','compile_stderr_log'}；"
                "tri ∈ not_applicable（还没有 main.tex，先写正文）/ unknown（没引擎、超时、"
                "这一次没编出 PDF —— `pdf_fresh=false` 就是「盘上那份是上一次编的」那一档）/ "
                "computed（**这一趟**拿到 PDF —— 页数与退出码如实带上，两栏不互相冒充）；"
                "`engine_stdout_tail` / `engine_stderr_tail` 是引擎自己说的话（截尾）—— "
                "编不过时先读它，别只看退出码；"
                "`compile_log` / `compile_stderr_log` 是这一趟编译的日志文件名（在 "
                "`out/package/` 下，`compile-<ts>.log` / `.stderr.log`）—— 要看整份日志就按 "
                "这两个键打开；"
                "失败：ok=False + kind=paper_no_source（还没写正文）/ "
                "paper_compile_failed（编译没成）"
            ),
            tags=("document", "paper", "exec"),
        )
    )
    registry.register(
        ToolSpec(
            name="doc.write_mapping",
            summary=_mapping_declaration_texts()["summary"],
            params={
                "type": "object",
                "properties": {
                    "project": {"type": "string", "minLength": 1, "maxLength": 300},
                    "rows": {"type": "array", "minItems": 1,
                             "description": "对应表的行：正文里每个定理/引理/命题/推论/例子/实验/"
                                            "**定义**各占一行；多证明时每条证明各占一行",
                             "items": _MAPPING_ROW_PARAMS},
                    "path_order": {
                        "type": "array", "items": {"type": "string"},
                        "description": _MAPPING_DECLARATION_TEXTS["path_order"],
                    },
                },
                "required": ["project", "rows"],
                "additionalProperties": False,
            },
            handler=lambda project, rows, path_order=None: _doc_write_mapping(
                workspace, project, rows, path_order=path_order, store=store),
            side_effect="write_local",
            roles=("G",),
            scenario="论文正文已就绪、要落对应表供读者追溯时",
            example="按行写表；返回三份落点与 state（pass / fail / unknown）",
            example_code=('doc.write_mapping(project="projects/p1", rows=[{"kind": "theorem", '
                          '"label": "thm:main", "env_no": 1, "ledger_id": "stmt:000004", '
                          '"proof_no": 1, "file": "proofs/thm.tex"}], '
                          'path_order=["lit:000000", "stmt:000004"])'),
            returns=_mapping_declaration_texts()["returns"],
            tags=("document", "paper", "write"),
        )
    )


