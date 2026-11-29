# -*- coding: utf-8 -*-
"""缺陷类别的读侧归类（从 `v_defect.py` 搬出；入口按名字回引）。

为什么单独成文件：`v_defect.py` 顶在 800 行软基线上，业主口径是「不许抬体量软
基线」⇒ 把「这一行的缺陷是哪一类」这段纯读搬出来：`fault_kind_of` 与它要的
形状谓词（`_findings_of` / `_fault_kind_text` / `_looks_like_*` / `_has_math_evidence`）
连同 `says_only_a_report_gap`。搬的是字节（函数体与 docstring 未改，只把
`verifications.ledger_axis` 那一处改成函数内惰性导入，避免与 `v_defect` 末尾的
跨模块导入成环）。

判据仍是 `v_defect.fault_kind_of` / `verifications.fault_kind_of` 这一个名字：
`v_defect.py` 在末尾原样回引本文件，读点不需要改。
"""

from __future__ import annotations

from typing import Any, Mapping

from .v_vocab import (
    FAULT_CAUSES,
    FAULT_KIND_VALUES,
    SECRETARY_JUDGE_KEY,
    _REPORT_GAP_MARKERS,
    _SELF_DECLARED_MARKERS,
    _STYLE_MARKERS,
)


def _findings_of(row: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """这一行的 findings 里形状可读的那几条（坏形状静默跳过 —— 读侧只做分类，不改历史）。"""
    raw = row.get("findings")
    if not isinstance(raw, (list, tuple)):
        return []
    return [one for one in raw if isinstance(one, Mapping)]


def _fault_kind_text(row: Mapping[str, Any]) -> str:
    """分类时要读的那段话：优先秘书的 `reason`，没有再退到 V 的 `why`。

    为什么先读秘书：98b 的 4 条程序性 fault 全部写在 `secretary_judge.reason` 里，
    行上的 findings 是空的（D3 §2.1：这不是"V 找到了程序性缺陷"，是秘书从"报告里没有
    出现某个句式"推出 fault）。读 `why` 只是兜底：老行没有 `reason` 时不要把整行读成
    "没有依据"，那会把它按 math 兜底（保守方向可接受，但读数会失真）。
    """
    got = row.get(SECRETARY_JUDGE_KEY)
    if isinstance(got, Mapping):
        reason = str(got.get("reason") or "").strip()
        if reason:
            return reason
    return str(row.get("why") or "").strip()


def _looks_like_report_gap(text: str) -> bool:
    """这句话是不是只在说「没有记录反例尝试」那一档（98b 的 4 条）。"""
    if "反例" not in text:
        return False
    return any(marker in text for marker in _REPORT_GAP_MARKERS)


def says_only_a_report_gap(text: str) -> bool:
    """写侧入口（D3 批 2）：这句话是不是只在说「没记录反例尝试」。

    为什么要有这一格公开的名字：业主 2026-11-09 裁定 ① 把这一档从 fault 判据里移出，
    而判据本体只有 :data:`_REPORT_GAP_MARKERS` 一处（98b 的 4 条逐字命中）。写侧
    （`agent_v/core.py` 的写行处）要用同一条判据做归类，不许另抄一张关键词表 ——
    两处各写一份，下一次改判据就会只改一处。读侧仍走
    :func:`fault_kind_of` 的 `legacy_shape` 那一支，两处共用这同一个谓词。
    """
    return _looks_like_report_gap(str(text or ""))


def _looks_like_self_declared(text: str) -> bool:
    """这句话是不是 V 自己说「我没逐行验证 / 我判不了」。"""
    return any(marker in text for marker in _SELF_DECLARED_MARKERS)


def _looks_like_style(text: str) -> bool:
    """这句话的依据是不是落在排版 / 术语 / 文风 / 价值判断上。"""
    return any(marker in text for marker in _STYLE_MARKERS)


def _has_math_evidence(row: Mapping[str, Any]) -> bool:
    """行上有没有数学证据：任一 `level=error` 的 finding，或 `defect_step` 非空。"""
    if row.get("defect_step") is not None:
        return True
    return any(str(one.get("level") or "") == "error" for one in _findings_of(row))


def fault_kind_of(row: Mapping[str, Any]) -> dict[str, Any]:
    """这一行的缺陷类别（纯读；D3 批 1 的唯一入口）。

    → `{kind, cause, source, why, report_gap}`

    - `kind` ∈ :data:`FAULT_KIND_VALUES`，或 `""`（不是缺陷 / 明确的 clean）；
    - `cause` ∈ :data:`FAULT_CAUSES` 或 `""`；`report_gap` 只在这里出现，不在 kind 里；
    - `source` ∈ :data:`FAULT_KIND_SOURCES`；`""` = 老行且不是 fault 行；
    - `report_gap`：`secretary_judge.report_gap` 的原话（干净行上的报告质量读数；
      老行没有这一格 ⇒ 空串）；
    - `why`：人读的一句依据（它引哪一条判据、读了哪几个字段）。

    ## 判据（按 D3 §3.1；业主 2026-11-09 裁定 ① 的收口版）

    0. 先看 `secretary_judge` 里有没有 `fault_kind` 这个键（键在不在 = 新行 / 老行，
       不新增字段）：
       - 键在 + 值为空 ⇒ `kind=""`，`source="row"`：明确的 clean（可投票）；
       - 键在 + 值为四类之一 ⇒ 那一类，`source="row"`；
       - 键在 + 值是 `report_gap`（批 1 的旧写法）或 `procedural` 且
         `fault_cause="report_gap"` ⇒ 归到 `kind=""`、`cause="report_gap"`（它不是缺陷）；
       - 键在 + 值不认识 ⇒ 按 `math` 收（fail-closed：一个拼错的 kind 不许静默解锁）。
    1. 键不在 ⇒ 老行，走下面三档读侧推定（不写盘、不改历史）。
    2. 行上有数学证据（`level=error` 的 finding 或 `defect_step`）⇒ `math`，
       `source="legacy_math_evidence"`。这一条永远优先于下面几条：任何
       "procedural/style 带着步号"的行都被折回 math（只往更严的方向折，D3 §5.3）。
    3. 秘书的话只在说「没有记录反例构造尝试」⇒ `kind=""`、`cause="report_gap"`、
       `source="legacy_shape"`。业主 2026-11-09 裁定 ①：它不是缺陷（不锁 sha、不挡签）；
       `kind` 留空是刻意的——这样 `is_a_vote` 不会把它当"矛盾行"吞掉。
    4. 依据落在排版 / 术语 / 文风 / 价值判断 ⇒ `style`，`source="legacy_shape"`。
    5. V 自己说「我没逐行验证 / 我判不了」⇒ `procedural`，`source="legacy_shape"`，
       `cause="self_declared"`。
    6. 上面都不命中、但形状是「verdict=成立 + findings 空 + unresolved_errors=0」⇒
       `procedural`，`source="legacy_shape"`（D3 §5.3 的第 2 条：98b 那 4 行就是它）。
    7. 其余 ⇒ `math`，`source="legacy_default"`（保守兜底：说不清的老行继续锁）。

    ## 为什么 `contract` 只从显式 kind 来

    `contract`（缺 `## 证明` / 引用不可核 / sha 不符 / 稿名解析不出）在现行架构里
    不经秘书：它由 `citation_gate` / `row_signable` / 依赖审计这些机械闸分走
    （D3 §3.4）。一行台账的字段里没有"稿名解析不出"这种事实，读侧硬猜只会把
    数学行误判成契约行（那会静默解锁）。所以老行不推定 `contract`——它只来自新行
    显式写下的那一格（`source="row"`）。这与"旧行一律 math 兜底"同一条纪律。

    ## 为什么 `verdict` 只在旧行推定里读

    新行有 `fault_kind` 这一格（哪怕值为空）时，`verdict` 一个字节都不读
    （p247：V 的判词只是陈述）。旧行没有那一格，才用 `verdict=成立` 当
    "V 没指出缺陷"的形状证据；它不是轴。
    """
    got = row.get(SECRETARY_JUDGE_KEY)
    has_key = isinstance(got, Mapping) and "fault_kind" in got
    report_gap = (str(got.get("report_gap") or "").strip()
                  if isinstance(got, Mapping) else "")
    if has_key:
        explicit = str(got.get("fault_kind") or "").strip()
        if not explicit:
            # D3 批 2：clean 行也会带一格 `cause`（唯一取值 `report_gap`）—— 它回答
            # 「这条 clean 判决为什么报告写得薄」。它不参与投票（`is_a_vote` 只读
            # axis / kind / checked / row_signable），只让裁定 ① 的那一档在读数里可查。
            clean_cause = str(got.get("fault_cause") or "").strip()
            clean_cause = clean_cause if clean_cause in FAULT_CAUSES else ""
            return {
                "kind": "", "cause": clean_cause, "source": "row",
                "report_gap": report_gap,
                "why": ("行上显式写了 fault_kind='' ⇒ 明确的 clean（键在 = 新行；"
                        "不套用老行的形状规则）"
                        + (f"；cause={clean_cause}" if clean_cause else "")
                        + (f"；报告质量读数 report_gap={report_gap!r}" if report_gap else "")),
            }
        if explicit == "report_gap":
            # 批 1 的旧写法：report_gap 曾放在 kind 里。读到它按新口径归到 cause，
            # 不按"不认识的 kind"折成 math（那会把一条报告缺口锁成数学缺陷）。
            return {
                "kind": "", "cause": "report_gap", "source": "row",
                "report_gap": report_gap,
                "why": ("行上显式写着 fault_kind='report_gap'（批 1 旧写法）⇒ 按新口径"
                        "归到 cause=report_gap、kind 留空（它不是缺陷，可算票）"),
            }
        if explicit in FAULT_KIND_VALUES:
            cause = ""
            if explicit == "procedural":
                raw_cause = str(got.get("fault_cause") or "").strip()
                cause = raw_cause if raw_cause in FAULT_CAUSES else ""
                if cause == "report_gap":
                    return {
                        "kind": "", "cause": "report_gap", "source": "row",
                        "report_gap": report_gap,
                        "why": ("行上显式写着 procedural + cause=report_gap ⇒ 按新口径"
                                "归到 kind=''、cause=report_gap（它不是缺陷，可算票）"),
                    }
            # 只往更严的方向折：带数学证据的行不许被说成"不锁"的那几类。
            if explicit in ("procedural", "style") and _has_math_evidence(row):
                return {
                    "kind": "math", "cause": "", "source": "guard:carries_math_evidence",
                    "report_gap": report_gap,
                    "why": ("行上显式写着 "
                            f"{explicit}，但它同时带着数学证据（error finding 或 defect_step）"
                            " ⇒ 强制折回 math（护栏只许往更严的方向折）"),
                }
            return {
                "kind": explicit, "cause": cause, "source": "row",
                "report_gap": report_gap,
                "why": f"行上显式写了 fault_kind={explicit!r}（source=row）",
            }
        return {
            "kind": "math", "cause": "", "source": "row", "report_gap": report_gap,
            "why": (f"行上显式写了不认识的 fault_kind={explicit!r} ⇒ 按 math 收"
                    "（fail-closed：一个拼错的类别不许静默解锁）"),
        }

    from . import verifications  # 门面字典：调用期查，本模块不参与 v_defect 的末尾导入环
    axis = verifications.ledger_axis(row)
    if axis != "fault":
        return {
            "kind": "", "cause": "", "source": "", "report_gap": report_gap,
            "why": (f"这一行不是 fault 行（axis={axis or '空'}）⇒ 没有缺陷类别"
                    if axis else "这一行没有秘书轴（未判成 / 老行没有这一格）⇒ 没有缺陷类别"),
        }

    findings = _findings_of(row)
    if _has_math_evidence(row):
        step = row.get("defect_step")
        return {
            "kind": "math", "cause": "", "source": "legacy_math_evidence",
            "report_gap": report_gap,
            "why": (f"行上带数学证据（defect_step={step!r}，"
                    f"error finding={sum(1 for f in findings if str(f.get('level') or '') == 'error')} 条）"
                    " ⇒ math（证据在行上，不是形状推定）"),
        }

    text = _fault_kind_text(row)
    if _looks_like_report_gap(text):
        return {
            "kind": "", "cause": "report_gap", "source": "legacy_shape",
            "report_gap": report_gap,
            "why": ("秘书的话只在说「没有记录反例构造尝试」，行上没有数学证据 ⇒ "
                    "cause=report_gap、kind 留空（业主 2026-11-09 裁定 ①：不算缺陷，"
                    "不锁 sha、不挡签；kind 留空是为了让 clean 行照常算票）"),
        }
    if _looks_like_style(text):
        return {
            "kind": "style", "cause": "", "source": "legacy_shape",
            "report_gap": report_gap,
            "why": "依据落在排版/术语/文风/价值判断（不归 V 判的面）⇒ style",
        }
    if _looks_like_self_declared(text):
        return {
            "kind": "procedural", "cause": "self_declared", "source": "legacy_shape",
            "report_gap": report_gap,
            "why": "V 自己说「没逐行验证 / 判不了」⇒ procedural（它没有做出判定）",
        }
    if (str(row.get("verdict") or "").strip() == "成立"
            and not findings
            and int(row.get("unresolved_errors") or 0) == 0):
        return {
            "kind": "procedural", "cause": "", "source": "legacy_shape",
            "report_gap": report_gap,
            "why": ("verdict=成立 + findings 空 + unresolved_errors=0 ⇒ procedural"
                    "（legacy_shape：按 D3 §5.3 的行形状推定）"),
        }
    return {
        "kind": "math", "cause": "", "source": "legacy_default",
        "report_gap": report_gap,
        "why": ("既不显式带 fault_kind、也没有可判的形状 ⇒ math"
                "（legacy_default：保守兜底，继续锁 sha）"),
    }
