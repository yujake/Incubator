# -*- coding: utf-8 -*-
"""经验继承（族内压实重编号）：映射先算、后落盘。

这一半只算：`renumber_plan` 给 `{族: {旧号: 新号}}` 与 `rel_map`；文本/行的重写帮手
也在这里（单趟替换，避免重编号链被连改两次）。落盘在 :mod:`agentflow.inherit_land`。
"""
from __future__ import annotations

import re
from typing import Any, Mapping

from . import manuscriptfamily as MF
from . import manuscriptids as MIDS
from .inherit_closure import _as_rel, _proof_sort_key


# ---------------------------------------------------------------- 重编号


def _family_and_id(rel: str) -> tuple[str, str]:
    """这份稿属于哪一族、旧号是多少（只认族目录；旧落点的 e-num 也认）。

    认不出（G 的论文稿 / `RESEARCH.md` / A 的投递快照）⇒ `("", "")`，不猜。
    """
    reading = MF.classify_manuscript(rel)
    if reading.get("tier") == MF.TIER_FAMILY:
        return str(reading.get("family") or ""), str(reading.get("manuscript_id") or "")
    if (str(reading.get("name_family") or "") == "e-num"
            and rel.startswith(MF.LEGACY_E_NUM_DIR + "/")
            and reading.get("manuscript_id")):
        return "e-num", str(reading.get("manuscript_id") or "")
    return "", ""


def _id_of_rel(rel: str) -> str:
    """规范手稿路径 ⇒ 裸稿号（认不出 ⇒ 空串，不猜）。"""
    reading = MF.classify_manuscript(rel)
    if reading.get("tier") == MF.TIER_FAMILY:
        return str(reading.get("manuscript_id") or "")
    return ""


def renumber_plan(closure: Mapping[str, Any]) -> dict[str, Any]:
    """族内压实映射（映射先算、后落盘）；同时给出"哪一份未引"的读数。

    返回::

        {"checked": bool, "by_family": {族: {旧号: 新号}},
         "rel_map": {源相对路径: 目标相对路径},
         "renamed": {族: [{old, new, source}]},
         "uncited": {族: [源相对路径]},
         "readings": {...}}

    算法：`{old: f"{i:06d}" for i, old in enumerate(sorted(cited))}` —— 单射、`new <= old`、
    族局部（与其它角色稿号无关，业主口径逐字）。E 的旧落点（草稿区 `work/` 下的 `E/`）
    一并按目标落点 `manuscripts/E/` 计入本族（继承天然要做掉那次目录迁移）。
    """
    if not closure.get("checked"):
        return {"checked": False, "by_family": {}, "rel_map": {}, "renamed": {},
                "uncited": {}, "readings": {"why": "引用闭包没查成"}}
    cited: dict[str, list[tuple[str, str]]] = {}
    for rel in closure.get("files") or {}:
        family, old = _family_and_id(rel)
        if family:
            cited.setdefault(family, []).append((old, rel))
    by_family: dict[str, dict[str, str]] = {}
    rel_map: dict[str, str] = {}
    renamed: dict[str, list[dict[str, str]]] = {}
    for family in MF.FAMILY_ORDER:
        items = sorted(cited.get(family, []), key=lambda pair: (int(pair[0]), pair[1]))
        if not items:
            continue
        mapping = {old: f"{i:06d}" for i, (old, _rel) in enumerate(items)}
        by_family[family] = mapping
        for old, rel in items:
            new_rel = MF.relpath(family, mapping[old])
            if new_rel != rel:
                rel_map[rel] = new_rel
                if mapping[old] != old:
                    renamed.setdefault(family, []).append(
                        {"old": old, "new": mapping[old], "source": rel, "target": new_rel})
    uncited = {family: list((closure.get("readings", {}).get("by_family", {})
                             .get(family, {}).get("uncited") or []))
               for family in MF.FAMILY_ORDER}
    return {
        "checked": True, "by_family": by_family, "rel_map": rel_map,
        "renamed": renamed, "uncited": uncited,
        "readings": {
            "families": {family: len(mapping) for family, mapping in by_family.items()},
            "renamed_count": sum(len(v) for v in renamed.values()),
            "e_num_old_landing_migrated": [rel for rel in rel_map
                                           if rel.startswith(MF.LEGACY_E_NUM_DIR + "/")],
        },
    }
# ---------------------------------------------------------------- 重写格


def _rewrite_text(text: str, rel_map: Mapping[str, str]) -> str:
    """把一段自由文本里逐字等于旧稿路径的串换成新路径（单趟、最长优先）。

    为什么必须单趟：重编号生成的是链（`F 000007→000005`、`F 000005→000004`）。
    若逐条 `str.replace`，`000007` 会先变 `000005`、再被第二条变成 `000004` ——
    一份稿被连着改了两次号。所以一次正则交替匹配、每个匹配只查一次映射表。
    """
    if not text:
        return text
    olds = [old for old in rel_map if old and old in text]
    if not olds:
        return text
    alternatives = "|".join(re.escape(old)
                            for old in sorted(olds, key=len, reverse=True))
    pattern = re.compile(r"(?<![\w./-])(?:" + alternatives + r")(?![\w/-])")
    return pattern.sub(lambda match: rel_map[match.group(0)], text)


def _rewrite_obj(obj: Any, rel_map: Mapping[str, str]) -> Any:
    """递归重写一段 JSON 里的旧稿路径（只动字符串，结构不变）。"""
    if isinstance(obj, str):
        return _rewrite_text(obj, rel_map)
    if isinstance(obj, list):
        return [_rewrite_obj(value, rel_map) for value in obj]
    if isinstance(obj, dict):
        return {key: _rewrite_obj(value, rel_map) for key, value in obj.items()}
    return obj


def _derive_manuscript_id(row: Mapping[str, Any]) -> tuple[str, str]:
    """从 `manuscripts` 反推 `(裸稿号, 族)` —— `manuscripts` 是唯一真相。

    为什么不能反过来（先映射 `manuscript_id` 再写）：真机 `stmt:000039` 的
    `manuscript_id=000013` 与它自己的 `manuscripts={1:…000002, 2:…000009}` 先天不一致
    （另一行 `stmt:000050` 的稿确实是 000013）；按裸号映射会把 000013→000009，于是
    `stmt:000039` 与 `stmt:000050` 撞在同一个裸号上。以路径为真相 ⇒ 取证明号最大
    的那一份（现行版本），并把这个"顺手修对"的事实写进读数，不静默改。
    """
    mss = row.get("manuscripts")
    if not isinstance(mss, Mapping) or not mss:
        return "", ""
    key = sorted(mss, key=_proof_sort_key)[-1]
    rel = _as_rel(mss.get(key))
    reading = MF.classify_manuscript(rel)
    if reading.get("tier") == MF.TIER_FAMILY:
        return str(reading.get("manuscript_id") or ""), str(reading.get("family") or "")
    return "", ""


def _old_primary_id(row: Mapping[str, Any]) -> str:
    """这一行的 `manuscripts` 里证明号最大那一份的旧裸稿号（认不出 ⇒ 空串）。"""
    mss = row.get("manuscripts")
    if not isinstance(mss, Mapping) or not mss:
        return ""
    key = sorted(mss, key=_proof_sort_key)[-1]
    return _id_of_rel(_as_rel(mss.get(key)))

def manuscript_counters(plan: Mapping[str, Any]) -> dict[str, int]:
    """每族手稿计数器 = 压实后的稿数（= 新最大号 + 1）；空族如实写 0。"""
    counters: dict[str, int] = {}
    for family in MF.FAMILY_ORDER:
        counters[MIDS.FAMILY_COUNTERS[family]] = len(plan.get("by_family", {}).get(family) or {})
    return counters
