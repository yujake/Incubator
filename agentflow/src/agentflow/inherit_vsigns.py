# -*- coding: utf-8 -*-
"""继承的签凭据：签文件的重写 + 「源盘已判 fault」这一格的标记。

2026-12-13 从 :mod:`agentflow.inherit_land` 拆出来（只为把那份文件拉回 800 行线内，
与 `specs/b_*_policy.py` 的拆法同一口径）：搬签这一支有三件事 —— 载体路径 / 字节 sha
的重写、签者格盖章、源盘 fault 扫描 —— 它们各自有独立的口径，放在一处反而让
`inherit_land` 那半（行与文件怎么落盘）读不清。

## 为什么要有「源盘 fault 扫描」（业主 2026-12-13：「继承不许把 fault 洗成有效签」）

现场（`projects/my-research-4`）：`4575b47a2f5f…` 在源工作区 2026-12-12T12:30:54 发签、
13:07:07 被判「有毛病」（`verifications/000171.jsonl#v-000004`，defect_step=3）并撤签；
21:44:53 继承仍把它整份搬进目标，06:24 起成为目标收工门的 blocker。

两张表上的东西：台账按"命题有没有继承"摘（`inherit_land._drop_uninherited_ledgers`），
签文件不摘 ⇒ 目标里出现一份"看起来已签、其实源盘已判缺陷"的签。所以搬签时逐份问一次
源盘（判据本体是 `verifications.sign_then_fault_scar`，含载体配对），命中就在目标
签文件上写 `known_defect`（状态「待修」+ 判词指针 + 载体），并保持撤签标记 —— 读侧
（`vsigns.sign_pathology` / `vsigns.known_defects` / 交付门的 `pending_fix`）因此读得到
"这一份是待修"，修复义务由 `obligations.sweep_fixes` 从这一格补开。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from . import inherit_signers as SIGNS   # 签者格盖章（`seal_sign`）
from . import vsigns as _VS


def rewrite_sign(path: Path, rel_map: Mapping[str, str],
                 id_maps: Mapping[str, Mapping[str, str]],
                 copied: Mapping[str, str], copied_sizes: Mapping[str, int],
                 audits: list[dict[str, str]]) -> dict[str, Any]:
    """`out/vsigns/<正文sha>.json`：改签名里的载体路径与登记 sha/字节数。

    `artifact_sha` 是正文 sha（不随稿头改名变），`artifact_path` / `manuscript_write.*`
    是载体路径；`manuscript_write.artifact.sha256` 是签块落盘后那份文件的字节 sha，
    稿头改过号就跟着变（登记面必须与盘上一致，否则读的人会看到 `registered=false`）。
    `manuscript_write.reading` 是签块那一行的快照（`mark` / `manuscript_id` /
    `identity_why` 三者里的旧号要一起改，否则快照与正文分家）。
    """
    from .inherit_renumber import SIGN_CELL_RE, _id_of_rel

    doc = json.loads(path.read_text(encoding="utf-8"))
    old_artifact = _as_rel_text(doc.get("artifact_path"))
    new_artifact = rel_map.get(old_artifact, old_artifact)
    old_id = _id_of_rel(old_artifact)
    new_id = _id_of_rel(new_artifact) or old_id
    got = _rewrite_obj(doc, rel_map, id_maps)
    if "artifact_path" in got:
        got["artifact_path"] = new_artifact
    write = got.get("manuscript_write")
    if isinstance(write, Mapping):
        write = dict(write)
        artifact = write.get("artifact")
        if isinstance(artifact, Mapping):
            artifact = dict(artifact)
            target = _as_rel_text(artifact.get("path"))
            if target in copied:
                artifact["sha256"] = copied[target]
                if "bytes" in artifact:
                    artifact["bytes"] = int(copied_sizes.get(target) or 0)
            write["artifact"] = artifact
        reading = write.get("reading")
        if isinstance(reading, Mapping):
            reading = dict(reading)
            for key in ("manuscript_id", "manuscript_key"):
                if reading.get(key) and new_id:
                    reading[key] = new_id
            if reading.get("mark") and old_id and new_id != old_id:
                reading["mark"] = SIGN_CELL_RE.sub(
                    lambda match: match.group(1) + new_id
                    if match.group(2) == old_id else match.group(0),
                    str(reading.get("mark")))
            if reading.get("identity_why") and old_id and new_id != old_id:
                reading["identity_why"] = str(reading.get("identity_why")).replace(
                    old_id, new_id)
            write["reading"] = reading
        got["manuscript_write"] = write
    audits.append({"table": "out/vsigns", "id": path.name, "field": "artifact_path",
                   "from": old_artifact, "to": new_artifact,
                   "why": "稿改名后签名里的载体路径同步"})
    return got


def _as_rel_text(value: Any) -> str:
    """路径格归一（与 `inherit_closure._as_rel` 同一口径；这里只做字符串，不碰盘）。"""
    text = str(value or "").strip().replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    return text


def _rewrite_obj(doc: Any, rel_map: Mapping[str, str],
                 id_maps: Mapping[str, Mapping[str, str]]) -> Any:
    """转发到 `inherit_renumber.rewrite_obj`（惰性 import：那个模块会回头引用本包）。"""
    from .inherit_renumber import rewrite_obj

    return rewrite_obj(doc, rel_map, id_maps)


def statement_id_of_sign(sign: Mapping[str, Any]) -> str:
    """签文件没写命题号时，从它记的台账锚点上反推（`verifications/<号>.jsonl#…`）。"""
    try:
        return str(_VS._sid_from_ledger(sign.get("ledger")) or "")
    except Exception:  # noqa: BLE001 —— 反推不出来不是缺陷判据的错
        return ""


def scan_sign_faults(*, source: Path, sign: Mapping[str, Any],
                     dest_rel: str) -> dict[str, Any]:
    """这一份要继承的签，在源盘上是不是已经判过 fault（纯读，三态）。

    判据本体只借用 `verifications.sign_then_fault_scar`（含 2026-12-13 的载体配对：
    同一份正文、另一份稿上的 fault 不算这一签的病态），本函数只把它翻译成"继承时
    已知"这一格标记。

    返回 `{checked, faulted, marker, why}`；读不成 ⇒ `checked=False` 且
    `faulted=False`（不拿"没查成"去拦继承，但读数里说清 —— 调用方写进 `readings`）。
    """
    out: dict[str, Any] = {"checked": False, "faulted": False, "marker": {}, "why": ""}
    sha = str(sign.get("artifact_sha") or "").strip().lower()
    if len(sha) != 64:
        out["why"] = (f"签文件没写 artifact_sha（收到 {sign.get('artifact_sha')!r}）"
                      " ⇒ 查不了")
        return out
    try:
        from . import verifications as VR

        got = dict(VR.sign_then_fault_scar(str(source), sha))
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"，不是"没有缺陷"
        out["why"] = f"源盘的签后 fault 读不出来（{type(exc).__name__}: {exc}）"
        return out
    out["checked"] = bool(got.get("checked"))
    if not got.get("blocker"):
        out["why"] = str(got.get("why") or "源盘上这一签没有后到的 fault")
        return out
    fault = dict(got.get("fault") or {})
    sid = str(sign.get("statement_id") or "").strip() or statement_id_of_sign(sign)
    out.update(faulted=True, marker={
        "state": "待修",
        "statement_id": sid,
        "proof_no": int(sign.get("proof_no") or 1) if sign.get("proof_no") else 1,
        "verification_id": str(fault.get("verification_id") or ""),
        "ledger": str(fault.get("ledger") or ""),
        "at": str(fault.get("at") or ""),
        "defect_step": fault.get("defect_step"),
        "fault_kind": str(fault.get("fault_kind") or ""),
        "manuscript": str(fault.get("manuscript") or ""),
        "sign_at": str(got.get("sign_at") or ""),
        "source": str(source).replace("\\", "/"),
        "why": ("源盘上这一签之后又落了站得住的 fault（" + str(got.get("why") or "")
                + "）⇒ 继承进目标的是「已知缺陷（待修）」，不是有效签"),
    })
    out["why"] = str(out["marker"].get("why") or "")
    return out


def mark_known_defects(doc: dict[str, Any], *, source: Path, dest_rel: str,
                       at: str, audits: list[dict[str, str]],
                       signer_reading: dict[str, Any]) -> dict[str, Any]:
    """搬签的那一笔：先问源盘有没有 fault，命中就把目标这一份标成「已知缺陷（待修）」。

    返回要落盘的那一份（命中时是新的 dict；没命中就原样返回）。永不抛：扫描失败只落
    读数（`fault_unreadable`），不改这一份签的别的格 —— 判据坏了不许把签弄坏。
    """
    try:
        scan = scan_sign_faults(source=source, sign=doc, dest_rel=dest_rel)
    except Exception as exc:  # noqa: BLE001 —— 扫描坏了：照旧搬，但要把没查成记下来
        scan = {"checked": False, "faulted": False, "marker": {},
                "why": f"扫描抛了（{type(exc).__name__}: {exc}）"}
    signer_reading["fault_scanned"] = int(signer_reading.get("fault_scanned") or 0) + 1
    if not scan.get("faulted"):
        if not scan.get("checked"):
            signer_reading.setdefault("fault_unreadable", []).append(
                {"sign": dest_rel, "why": str(scan.get("why") or "")})
        return doc
    marker = dict(scan.get("marker") or {})
    got = dict(doc)
    got["known_defect"] = marker
    # 已知缺陷的签不许当有效签：撤签标记一并写进目标（源盘可能已经撤过，也可能漏撤 ——
    # 目标这一份自己说清楚）。
    got["withdrawn"] = True
    got["contested"] = True
    got.setdefault("withdrawn_at", str(marker.get("at") or at))
    got.setdefault("withdrawn_reason",
                   "inherited_known_defect#" + str(marker.get("verification_id") or ""))
    got.setdefault("withdrawn_by", "inherit:known_defect")
    signer_reading.setdefault("sign_faulted", []).append(
        {"sign": dest_rel, "sha": str(got.get("artifact_sha") or ""),
         "verification_id": str(marker.get("verification_id") or ""),
         "defect_step": marker.get("defect_step"),
         "manuscript": str(marker.get("manuscript") or ""),
         "why": str(scan.get("why") or "")})
    audits.append({
        "table": "out/vsigns", "id": Path(dest_rel).name, "field": "known_defect",
        "from": "", "to": str(marker.get("verification_id") or ""),
        "why": "源盘已判 fault 并撤回 ⇒ 继承进目标的是「已知缺陷（待修）」"})
    return got


def stage_sign(*, source: Path, source_path: Path, dest_rel: str,
               rel_map: Mapping[str, str], id_maps: Mapping[str, Mapping[str, str]],
               copied_sha: Mapping[str, str], copied_sizes: Mapping[str, int],
               audits: list[dict[str, str]], signer_reading: dict[str, Any],
               at: str) -> dict[str, Any]:
    """搬一份签：重写载体 → 盖签者格 → 标已知缺陷（返回要落盘的那一份）。

    签文件里的签者格只有信封那一格（`envelope.issued_by`）：签的有效性靠
    `artifact_sha` / `passes` / 台账锚点，不靠签者名。
    """
    got = rewrite_sign(source_path, rel_map, id_maps, copied_sha, copied_sizes, audits)
    got, changed_cells = SIGNS.seal_sign(
        got, source=source, at=at, ident=dest_rel, audits=audits)
    if changed_cells:
        signer_reading["signs"] += 1
        signer_reading["cells"] += len(changed_cells)
    else:
        signer_reading["skipped_signs"] += 1
    return mark_known_defects(got, source=source, dest_rel=dest_rel, at=at,
                              audits=audits, signer_reading=signer_reading)
