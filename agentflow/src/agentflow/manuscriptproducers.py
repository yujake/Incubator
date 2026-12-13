# -*- coding: utf-8 -*-
"""手稿族的产出方读数。

事实来源只有手稿路径的族前缀；父名单从 `capabilities.ALLOWED_EDGES` 现算
（形状是 `dict[str, frozenset[str]]`，不是 `list[tuple]`）。本模块不做写盘、
不读台账 —— 写行那一侧是 `verifications._producer_cells`。
"""
from __future__ import annotations

from typing import Any, Mapping

from . import manuscriptfamily as _MFAM

#: 角色 ⇒ 它能产出 / 承接的手稿族（单一来源；下面的 `PRODUCER_OF_FAMILY` 由它反向派生）。
#:
#: 2026-12-13（业主：「B 只能增加 B 稿进责任面，F 只能追加 F 稿进责任面等等，不能乱掉」）：
#: 认领与转交都在写口里核这张表，越族一律受控拒 —— 不靠调用方自觉，也不靠工具包装层。
#:
#: 为什么每行是元组：E 有两族（`e-proof` 证明稿与 `e-num` 普通数值稿）；其余角色各一族。
#: `G` 写的是论文稿（`manuscripts/G/`），它不是手稿族（`FAMILY_ORDER` 里没有 `g-proof`）
#: ⇒ 空元组，不是「漏了一族」。`H` / `L` / `M` / `V` 不产出任何手稿族 ⇒ 同样空元组。
ROLE_FAMILIES: dict[str, tuple[str, ...]] = {
    "A": ("a-report",),
    "B": ("b-proof",),
    "C": ("c-analysis",),
    "D": ("d-research",),
    "E": ("e-proof", "e-num"),
    "F": ("f-proof",),
    "G": (),
    "H": (),
    "L": (),
    "M": (),
    "V": (),
}

#: 稿族 ⇒ 产出方角色（由 :data:`ROLE_FAMILIES` 反向派生，不另写第二份名单）。
#:
#: 为什么反向派生而不是各写一份：族与角色的对应一旦分成两张表，改一张、忘另一张时
#: 「谁能接哪一族」会与「谁是产出方」各说各话，而判据只守其中一处 —— 本轮把认领写口
#: 接在 `ROLE_FAMILIES` 上，这里就只许是它的投影。
PRODUCER_OF_FAMILY: dict[str, str] = {
    family: role for role, families in ROLE_FAMILIES.items() for family in families
}

assert set(PRODUCER_OF_FAMILY) == set(_MFAM.FAMILY_ORDER), (
    f"ROLE_FAMILIES 覆盖的族 {sorted(PRODUCER_OF_FAMILY)} 与 "
    f"manuscriptfamily.FAMILY_ORDER {sorted(_MFAM.FAMILY_ORDER)} 不一致 —— "
    "新增一族必须显式登记它的产出角色（认领 / 转交的族闸读的就是这张表）"
)
assert len(PRODUCER_OF_FAMILY) == sum(len(x) for x in ROLE_FAMILIES.values()), (
    "ROLE_FAMILIES 里同一族出现了两次 —— 一个族只能有一个产出角色，否则认领族闸有两个口径"
)

UNKNOWN = "unknown"


# --------------------------------------------------------------------- 产出方
def parents_of(child_role: str) -> dict[str, Any]:
    """`child_role` 的父名单：从 `capabilities.ALLOWED_EDGES` 现算（不写死字面量）。

    返回 `{checked, parents, source, why}`。`checked=False` = edges 读不出来
    （那一档不许当成「没有父」）。值容器逐项 `in` 判，`frozenset` / `list` / `tuple`
    都吃 —— 形状本身由 capabilities 决定，本函数不抄一份类型断言。
    """
    out: dict[str, Any] = {"checked": False, "parents": [], "source": "",
                           "why": ""}
    try:
        from . import capabilities as _CAP

        edges = getattr(_CAP, "ALLOWED_EDGES", None)
    except Exception as exc:  # noqa: BLE001 —— 读不成要如实说
        out["why"] = f"`capabilities.ALLOWED_EDGES` 读不出来（{type(exc).__name__}: {exc}）"
        return out
    if not isinstance(edges, Mapping):
        out["why"] = ("`capabilities.ALLOWED_EDGES` 不是映射（"
                      f"{type(edges).__name__}）⇒ 父名单判不了")
        return out
    role = str(child_role or "").strip()
    parents = sorted(str(frm) for frm, tos in edges.items()
                     if role and _contains(tos, role))
    out.update(checked=True, parents=parents,
               source="capabilities.ALLOWED_EDGES",
               why=("" if parents else f"`{role}` 没有任何入边（不是「父名单读不成」）"))
    return out


def _contains(container: Any, value: str) -> bool:
    try:
        return value in container
    except TypeError:  # 坏形状：当成不包含（调用方另有 checked 读数）
        return False


def producer_of(rel: Any, *, roster_role: str = "", child_role: str = "") -> dict[str, Any]:
    """手稿路径 ⇒ 产出方读数（事实来源只有路径的族前缀）。

    `roster_role` 只作对账（V 的秘书从名册读到的父角色）：它与路径族不一致时
    记 `roster_mismatch=True`，但 `producer_role` 永远取路径那一份 —— 调用方 /
    模型自报不能改写事实。

    返回键：`producer_role` / `producer_code` / `family` / `tier` / `manuscript_id` /
    `checked` / `roster_role` / `roster_mismatch` / `in_parent_roster` / `parents` /
    `why` / `problem`。
    """
    raw = str(rel or "").strip().replace("\\", "/")
    out: dict[str, Any] = {
        "producer_role": UNKNOWN, "producer_code": "", "family": "", "tier": "",
        "manuscript_id": "", "checked": False, "roster_role": str(roster_role or ""),
        "roster_mismatch": False, "in_parent_roster": False, "parents": [],
        "why": "", "problem": "",
    }
    if not raw:
        out["why"] = "没有手稿路径 ⇒ 产出方判不了（不是「产出方是 F」）"
        out["problem"] = "no_manuscript_path"
        return _with_parent_check(out, child_role)
    reading = _MFAM.classify_manuscript(raw)
    tier = str(reading.get("tier") or "")
    family = str(reading.get("family") or "")
    out.update(family=family, tier=tier,
               manuscript_id=str(reading.get("manuscript_id") or ""))
    if tier == _MFAM.TIER_FAMILY and family in PRODUCER_OF_FAMILY:
        out.update(producer_role=PRODUCER_OF_FAMILY[family], checked=True,
                   why=f"`{raw}` 的族是 {family} ⇒ 产出方 {PRODUCER_OF_FAMILY[family]}")
    else:
        out.update(producer_role=UNKNOWN, checked=False, problem=str(
            reading.get("code") or "family_unrecognized"),
            why=(f"`{raw}` 认不出生产族（tier={tier or '?'}，family={family or '?'}）⇒ "
                 "产出方记 unknown，不猜一个角色"))
    hint = str(roster_role or "").strip()
    if hint and out["producer_role"] != UNKNOWN and hint != out["producer_role"]:
        out["roster_mismatch"] = True
        out["why"] += (f"；名册里的父角色是 {hint}，与路径族不一致 ⇒ "
                       "以路径族为准（自报不改写事实）")
    return _with_parent_check(out, child_role)


def _with_parent_check(out: dict[str, Any], child_role: str) -> dict[str, Any]:
    role = str(child_role or "").strip()
    if not role:
        return out
    got = parents_of(role)
    out["parents"] = list(got.get("parents") or [])
    out["parent_check_checked"] = bool(got.get("checked"))
    producer = str(out.get("producer_role") or "")
    out["in_parent_roster"] = bool(
        got.get("checked") and producer and producer != UNKNOWN
        and producer in (got.get("parents") or []))
    if not got.get("checked"):
        out["why"] += "；父名单没读成（这一格不是「不在名单里」）"
    elif producer and producer != UNKNOWN and not out["in_parent_roster"]:
        out["problem"] = out.get("problem") or "producer_not_a_parent"
        out["why"] += (f"；产出方 {producer} 不在 `{role}` 的父名单 "
                       f"{out['parents']} 里 ⇒ 这一格对不上")
    return out


def verification_producer_reading(row: Mapping[str, Any] | None) -> dict[str, Any]:
    """读一条验证行的产出方格（老行没有这一格 ⇒ 三态的第一态 `unknown`）。"""
    doc = dict(row or {})
    role = str(doc.get("producer_role") or "").strip()
    code = str(doc.get("producer_code") or "").strip()
    # 2026-12-09：`producer_code` 从「名册名」改成「绝对编码（台账号）」，新行同时写
    # `producer_name`（展示格）。老行没有 `producer_name` ⇒ 那一格放的是名册名，
    # 不许把它当编码读（不拿名字兜底）；`checked=True, producer_code=""` = 查过了、
    # 这一行没有绝对编码。
    legacy_name = ""
    if "producer_name" not in doc and code:
        legacy_name = code
        code = ""
    if not role:
        return {"checked": False, "producer_role": UNKNOWN, "producer_code": "",
                "producer_name": str(doc.get("producer_name") or legacy_name or ""),
                "why": ("老行没有 `producer_role` 这一格 ⇒ 产出方 unknown"
                        "（不是「产出方是 F / B / E」，也不硬填一个）")}
    if role == UNKNOWN:
        return {"checked": False, "producer_role": UNKNOWN, "producer_code": code,
                "producer_name": str(doc.get("producer_name") or legacy_name or ""),
                "why": str(doc.get("producer_problem") or doc.get("producer_why")
                           or "这一行写了 unknown：路径族认不出 ⇒ 不猜")}
    return {"checked": True, "producer_role": role, "producer_code": code,
            "producer_name": str(doc.get("producer_name") or legacy_name or ""),
            "why": str(doc.get("producer_problem") or "")}




def _manuscript_id_of(rel: str) -> str:
    return str(_MFAM.classify_manuscript(rel).get("manuscript_id") or "")



