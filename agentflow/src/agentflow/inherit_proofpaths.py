# -*- coding: utf-8 -*-
"""继承命题的证明路径过滤与重编号（从 inherit_filter 拆出，防文件过 800 行）。"""
from __future__ import annotations

import copy
from pathlib import Path
from typing import Any, Mapping

from . import schema as S

NON_PROPOSITION_KINDS: tuple[str, ...] = tuple(S.STATEMENT_NON_PROPOSITION_KINDS)


def _id_field() -> str:
    return str(S.TABLES["statements"]["id_field"])


def keep_signed_proof_paths(root: str | Path, row: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """命题的证明路径只留「自己的 V 签盖住的」那些，并重编路径号。

    2026-12-19 真机验收（000000 继承后 10 条路径、其中混着借用签的副本与未签
    历史稿）：源 000030 的 manuscripts 有 10 槽；继承时若整行搬，会把未签/借签的
    路径与手稿一起带进目标。口径：
      - 好路径 = vsigns.sign_reading(该路径) 的 state 为 signed（签盖的就是这一份）；
      - 现行 proof_no 若只读到 signed_other_copy（同一正文的另一份副本有签），
        保留它以免断现行指针；其余 unsigned / signed_other_copy / rejected 全剔除；
      - 其余已签路径（含历史版本、同路径多槽）全保留，手稿照搬；
      - 剩余路径的 proof_no 按旧号升序重编为 1..N，并同步 proofs / proof_history /
        reviewed_by / _grade_recomputed 里的 proof_no（sha 不动）；被剔除路径对应
        的 proofs / proof_history 条目一并去掉。
    返回 (新行, 读数)。读数进 filter_tables 的 readings.proof_paths 供台账复核。
    """
    sid = str(row.get(_id_field()) or "")
    kind = str(row.get("kind") or "")
    mss = row.get("manuscripts")
    report: dict[str, Any] = {"stmt_id": sid, "kept": [], "dropped": [],
                              "renumbered": []}
    if kind in NON_PROPOSITION_KINDS or not isinstance(mss, Mapping) or not mss:
        return dict(row), report
    from . import vsigns as _VS
    current = str(row.get("proof_no") or "")
    kept: dict[str, str] = {}
    states: dict[str, str] = {}

    def _path_sort_key(raw: Any) -> tuple[int, int, str]:
        text = str(raw)
        return (0, int(text), text) if text.isdigit() else (1, 0, text)

    for raw_key in sorted(mss, key=_path_sort_key):
        key = str(raw_key)
        path = str(mss.get(raw_key) or "")
        try:
            reading = _VS.sign_reading(root, statement_id=sid, proof_no=key,
                                       manuscript_path=path)
            state = str(reading.get("state") or "")
            checked = bool(reading.get("checked"))
        except Exception:  # noqa: BLE001 —— 读不成按不合格路径处理（fail-closed）
            state, checked = "unreadable", False
        states[key] = state
        keep = state == "signed" or (key == current and state == "signed_other_copy")
        if keep:
            kept[key] = path
            report["kept"].append({"proof_no": key, "path": path, "state": state})
        else:
            report["dropped"].append({"proof_no": key, "path": path,
                                      "state": state, "checked": checked})
    if not kept:
        # 一条已签路径都没有（异常源）：整行原样退回，不靠猜重编把现行指针改坏。
        report["kept"] = []
        return dict(row), report
    order = sorted(kept, key=_path_sort_key)
    remap = {old: str(i + 1) for i, old in enumerate(order)}
    for old, new in remap.items():
        if old != new:
            report["renumbered"].append({"old": old, "new": new})
    new_row = copy.deepcopy(dict(row))

    def _same_type(old: Any, new: str) -> Any:
        return int(new) if isinstance(old, int) and not isinstance(old, bool) else str(new)

    def _remap_proof_nos(obj: Any) -> None:
        if isinstance(obj, dict):
            for k, v in list(obj.items()):
                if k == "proof_no" and not isinstance(v, (dict, list)):
                    old = str(v)
                    if old in remap:
                        obj[k] = _same_type(v, remap[old])
                elif isinstance(v, (dict, list)):
                    _remap_proof_nos(v)
        elif isinstance(obj, list):
            for one in obj:
                if isinstance(one, (dict, list)):
                    _remap_proof_nos(one)

    new_mss: dict[str, Any] = {}
    for old in order:
        new_mss[remap[old]] = kept[old]
    new_row["manuscripts"] = new_mss
    old_shas = row.get("manuscript_sha256")
    if isinstance(old_shas, Mapping):
        new_row["manuscript_sha256"] = {remap[old]: old_shas[old]
                                        for old in order if old in old_shas}
    kept_old = set(order)
    for list_key in ("proofs", "proof_history"):
        items = new_row.get(list_key)
        if not isinstance(items, list):
            continue
        kept_items: list[Any] = []
        for item in items:
            # 这里还处在「旧 proof_no」坐标里：先按 kept_old 筛，重编在 _remap_proof_nos。
            pn = item.get("proof_no") if isinstance(item, Mapping) else None
            if pn in (None, "") or str(pn) in kept_old:
                kept_items.append(item)
            else:
                report.setdefault("dropped_proof_entries", []).append(
                    {"list": list_key, "proof_no": str(pn)})
        new_row[list_key] = kept_items
    _remap_proof_nos(new_row)
    # 证明号重编不只影响带 "proof_no" 键的标量格：证据位里还有三张“按证明号做键”
    # 的字典（reviewed_by_proof / reviewed_sha_by_proof / optimized_by_proof）。
    # 旧实现只递归改 "proof_no" 标量 ⇒ 这三张表的键仍是旧号：轻则现行号查不到
    # V 签（mapping 写「未读到」、v_signature 空），重则旧号与新号相撞（旧键 3
    # 的表项被当成新 3 的签）。跟着同一份 remap 重排键；被剔除路径的旧键丢弃。
    bits = new_row.get("bits") if isinstance(new_row.get("bits"), Mapping) else None
    holders: list[Any] = []
    if isinstance(bits, Mapping):
        holders.append(bits)
        if isinstance(bits.get("evidence"), Mapping):
            holders.append(bits.get("evidence"))
    for holder in holders:
        for map_key in ("reviewed_by_proof", "reviewed_sha_by_proof",
                        "optimized_by_proof"):
            table = holder.get(map_key)
            if isinstance(table, Mapping):
                holder[map_key] = {
                    remap[str(k)]: v for k, v in table.items()
                    if str(k) in remap
                }
    return new_row, report


def credential_proof_no(statements: Mapping[str, Mapping[str, Any]], *,
                        statement_id: str = "", manuscript: str = "",
                        sha: str = "", old_proof_no: str = "") -> str:
    """给复核台账 / 签文件里的一行找目标行上的新 proof_no（纯读，不猜）。

    继承会按 ``keep_signed_proof_paths`` 重排命题的 proof_no，但复核台账
    （``verifications/<sid>.jsonl`` / ``pending/*.jsonl``）与 ``out/vsigns`` 是
    按正文 sha 命名的侧文件，旧实现只改了路径、没改 ``proof_no``。于是现行号的
    V 签按号读不到，被剔除稿的旧号还会与新号相撞。

    这里只按「同一命题行上的 manuscripts[新号] == 这份稿」找；同路径重号（同一
    正文挂多个槽）时优先保留 ``old_proof_no`` 若它仍是该路径的槽，其次现行
    ``proof_no``，否则取最小槽。找不到返回空串（调用方按"未继承/不动"处置）。
    """
    row = statements.get(str(statement_id)) if isinstance(statements, Mapping) else None
    if not isinstance(row, Mapping) and isinstance(statements, Mapping) and manuscript:
        # 签文件（out/vsigns）没有 statement_id，只有 artifact_path：按稿路径在目标
        # 命题行里唯一反查（多行同稿则不猜，留给调用方保持原值）。
        matches = [r for r in statements.values()
                   if isinstance(r, Mapping)
                   and manuscript in (r.get("manuscripts") or {}).values()]
        if len(matches) == 1:
            row = matches[0]
    if not isinstance(row, Mapping):
        return ""
    mss = row.get("manuscripts") if isinstance(row.get("manuscripts"), Mapping) else {}
    rel = str(manuscript or "")
    sha_low = str(sha or "").strip().lower()
    cands: list[str] = []
    if rel:
        cands = [str(k) for k, v in mss.items() if str(v) == rel]
    if not cands and sha_low:
        # 路径对不上时按台账的 manuscript_sha256（继承后写入的正文 sha）兜底
        recorded = row.get("manuscript_sha256") if isinstance(row.get("manuscript_sha256"), Mapping) else {}
        cands = [str(k) for k in mss if str(recorded.get(k) or "").strip().lower() == sha_low]
    if not cands:
        return ""
    old = str(old_proof_no or "")
    cur = str(row.get("proof_no") or "")
    if old in cands:
        return old
    if cur in cands:
        return cur
    return sorted(cands, key=lambda x: (0, int(x)) if x.isdigit() else (1, x))[0]
