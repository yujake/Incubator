# -*- coding: utf-8 -*-
"""一行 `statements` 的两格自洽：`proof_text` ↔ `proof_sha256`、`manuscript_id` ↔ 现行稿号。

## 这两格为什么会长歪（2026-11-30 两处真机，见 `temp/repairdirty/REPORT.md` ①）

工作区 A（`projects/ode-cdc-p346`）与工作区 B（`temp/inherit-impl/target-e2e`）的
`stmt:000039` 是同一形态：行上的 `proof_text` 停在第 1 份证明的正文（3987 字、正文
sha `b66b68d2…`），而 `proof_sha256` 已经是第 2 份证明的（`015e6b9a…`）—— 现行正文
没落到行内。只有 A 还多一处：`manuscript_id=000013`，而 `proof_no=2` 指向
`manuscripts/F/f-proof-000009.md`（号 000009）。

两处都不是「`proof_sha256` 不在 `manuscript_sha256` 里」那种假脏：后者比的是
正文 sha（`## 证明` 那一节，`proofregistry.proof_sha`）与整文件字节 sha
（`manuscriptpaths.manuscript_byte_sha`）两把本来就不同的尺。本模块把两把尺并列写进
读数（`proof_text_sha` / `manuscript_byte_sha`），正是为了不让"尺不同"再被读成"值脏"。

## 两把尺（只认这两把，不新造第三把）

- 正文 sha：:func:`proofregistry.proof_sha` —— 手稿取 `## 证明` 那一节、去首尾空行；
  一段没有小节标题的正文逐字节就是它。V 签盖的是同一把尺。
- 稿号：:func:`manuscriptfamily.parse` 的 `manuscript_id`（`vsigns.manuscript_id_of`
  的解析本体）——「号从路径取」，不猜。

## 修法（只由 `agentflow repair --fix-… --apply` 调用）

- `proof_text` 对齐到 `proof_sha256` 指向的那一版正文。候选顺序：`proofs[proof_no]`
  的 `text`，或现行稿 `manuscripts[proof_no]` 的 `## 证明`。候选必须先用同一把尺
  算回 `proof_sha256` 才写；两个都对不上 ⇒ 记 `unknown`（不猜、不拿"最像的那一份"顶替）。
- `manuscript_id` 对齐到 `proof_no` 指向的那份稿的号（号从路径取）。

两个子动作都：缺省 dry-run（一个字节都不写）、`--apply` 才写盘（一行一笔事务）、
幂等（修完再跑一次，`changes` 为空）。修完逐格回读盘，只有盘上真是目标值才记
`written`，否则记 `unmoved`。
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

from . import depsection as DS
from . import manuscriptfamily as MFAM
from . import manuscriptpaths as MP
from . import proofregistry as PR
from . import schema as S
from . import statementledger as SL
from .v_vocab import PROOFS_KEY

#: 格名：行内证明正文（canonical / 现行那一版）。
PROOF_TEXT_CELL = "proof_text"
#: 格名：这一行现在是哪份稿（裸稿号）。
MANUSCRIPT_ID_CELL = "manuscript_id"
#: 本模块能修的两格（顺序就是 CLI 打印的顺序）。
REPAIR_CELLS: tuple[str, ...] = (PROOF_TEXT_CELL, MANUSCRIPT_ID_CELL)

#: 行上记「这一版正文 sha」的那一列（V 签同一把尺的对拍目标）。
PROOF_SHA_KEY = "proof_sha256"

#: 逐格三档：该改 / 已经一致 / 不适用（没有可比的对象）。
DIRTY = "dirty"
CONSISTENT = "consistent"
NOT_APPLICABLE = "not_applicable"
#: 第四档：该查而没查成（稿读不出来 / 记录读不出来）—— 不是「一致」，也不是「不适用」。
UNKNOWN = "unknown"


def _text(value: Any) -> str:
    return str(value or "")


def _proof_no(row: Mapping[str, Any]) -> int:
    """这一行现在指向第几份证明（`proof_no`；缺省/坏值按 1，与收录回执同一口径）。"""
    try:
        got = int(row.get("proof_no") or 0)
    except (TypeError, ValueError):
        got = 0
    return got if got >= 1 else 1


def current_manuscript(row: Any) -> dict[str, Any]:
    """这一行的现行证明稿：优先按行上的 `proof_no` 取，不按最大证明号取。

    这是对应表附录、继承筛选、继承重编号共用的那一处选择：`manuscripts` 的键是
    证明号，哪一份是现行稿由 `proof_no` 这根指针说。证明号最大只说明最后写进去的
    那一份是几号，不说明它是否现行。

    返回 `{checked, proof_no, path, source, why}`（纯读）：
    - `proof_no` 读得出且 `manuscripts` 有该号 ⇒ `source="proof_no"`，给那一份；
    - 行上没有 `proof_no`（缺键 / 空串 / `None`）⇒ 退回证明号最大的那一份
      （`source="max_no"`，老盘的退回口径，不是第二个"现行"定义）；
    - `proof_no` 给了却读不成正整数，或 `manuscripts` 里没有那一号 ⇒ `path=""`，
      不拿别的号顶替（指针坏了要让人看见，静默换一份比读空更坏）。
    - `checked=False` 只在命题行读不出来 / `manuscripts` 那一格坏了时出现。
    """
    out: dict[str, Any] = {"checked": False, "proof_no": "", "path": "",
                           "source": "", "why": ""}
    if not isinstance(row, Mapping):
        out["why"] = "命题行读不出来（不是映射）⇒ 现行稿读不出"
        return out
    records, problems = MP._per_path_records(row)
    if problems:
        out["why"] = "；".join(problems[:3])
        return out
    out["checked"] = True
    if not records:
        out["why"] = "这一行没有 manuscripts 记录（不是「现行稿在某一号」）"
        return out
    raw = row.get("proof_no")
    missing = raw is None or str(raw).strip() == ""
    if not missing:
        try:
            no = int(str(raw).strip())
        except (TypeError, ValueError):
            no = 0
        out["proof_no"] = str(no) if no >= 1 else ""
        if no < 1:
            out["why"] = (f"`proof_no` 读不成正整数（收到 {raw!r}）⇒ 不拿别的号顶替，"
                          "也不退回最大证明号")
            return out
        out["source"] = "proof_no"
        one = records.get(no)
        if one is None:
            out["why"] = (f"`manuscripts` 里没有证明号 {no} 的那一份 ⇒ 不拿别的号顶替"
                          f"（现有证明号：{sorted(records)}）")
            return out
        out.update(path=str(one.get("path") or ""),
                   why=f"按行上的 `proof_no={no}` 取 `{one.get('path')}`")
        return out
    no = max(records)
    one = records[no]
    out.update(proof_no=str(no), path=str(one.get("path") or ""), source="max_no",
               why=(f"行上没有 `proof_no` ⇒ 退回证明号最大的 {no}"
                    f"（`{one.get('path')}`，老盘的退回口径）"))
    return out


def _proofs_entry(row: Mapping[str, Any], proof_no: int) -> dict[str, Any] | None:
    """`proofs` 里证明号 = `proof_no` 的那一版（没有 ⇒ `None`，不猜"最后一条"）。"""
    entries = row.get(PROOFS_KEY)
    if not isinstance(entries, (list, tuple)):
        return None
    for entry in entries:
        if not isinstance(entry, Mapping):
            continue
        try:
            no = int(entry.get("proof_no") or 0)
        except (TypeError, ValueError):
            continue
        if no == proof_no:
            return dict(entry)
    return None


def _body_text(reading: Mapping[str, Any]) -> str:
    """一份稿的 `## 证明` 正文（去首尾空行 —— 与 `proof_sha` 对正文那一档同一归一）。"""
    return str(reading.get("body") or "").strip("\n")


def manuscript_proof_reading(root: Any, rel: Any) -> dict[str, Any]:
    """一份稿的正文读数：在不在盘、`## 证明` 三态、正文 sha、两把尺并列。

    返回 `{checked, state, path, text, body, proof_sha, byte_sha, why}`。

    - `checked=False`：文件不在盘 / 读不出来（三态里的"没读到"，不是"没有这一节"）；
    - `state` 取 `depsection.PROOF_PRESENT` / `PROOF_ABSENT`（`unreadable` 只在
      `checked=False` 那一支出现）；
    - `proof_sha` 是正文 sha（`## 证明`，V 签同一把尺）；`byte_sha` 是整文件
      字节 sha。两把尺故意并列：`manuscript_sha256` 记的是后者。
    """
    out: dict[str, Any] = {
        "checked": False, "state": "", "path": _text(rel), "text": "", "body": "",
        "proof_sha": "", "byte_sha": "", "why": "",
    }
    if not out["path"]:
        out["why"] = "没有稿路径 ⇒ 这一份没读到（不是「没有 ## 证明」）"
        return out
    got = DS.read_proof_body(root, out["path"])
    if not got.get("checked"):
        out["state"] = _text(got.get("state"))
        out["why"] = _text(got.get("why")) or "稿读不出来"
        return out
    text = _text(got.get("text"))
    out.update(checked=True, state=_text(got.get("state")), text=text,
               body=_body_text(got), proof_sha=PR.proof_sha(text),
               byte_sha=hashlib.sha256(text.encode("utf-8")).hexdigest(),
               why=_text(got.get("why")))
    return out


def row_cell_readings(root: Any, row: Mapping[str, Any]) -> dict[str, Any]:
    """一行的两格读数（纯读；不判要不要修，只给"现在各是什么、比得上吗"）。

    返回键分四组：正文那一格（`proof_text_*`）、`proofs` 那一版（`proofs_*`）、
    稿那一格（`manuscript_*`，含两把尺）、稿号那一格（`manuscript_id_*`）。
    每一格的 `*_ok` 是三态：`True` 一致 / `False` 不一致 / `None` 不适用或没查成
    —— 后两者由 `*_why` 说清是哪一种（绝不把"没查成"折成"一致"）。
    """
    data = dict(row or {}) if isinstance(row, Mapping) else {}
    pno = _proof_no(data)
    target = _text(data.get(PROOF_SHA_KEY)).strip().lower()
    text = _text(data.get("proof_text"))
    out: dict[str, Any] = {
        "checked": True, "stmt_id": _text(data.get("stmt_id")),
        "proof_no": pno, "proof_sha256": target,
        # 正文那一格
        "proof_text_sha": PR.proof_sha(text), "proof_text_ok": None,
        "proof_text_state": "", "proof_text_why": "",
        # `proofs` 那一版
        "proofs_text_sha": "", "proofs_ok": None, "proofs_why": "",
        # 稿那一格
        "manuscript_path": "", "manuscript_state": "", "manuscript_proof_sha": "",
        "manuscript_byte_sha": "", "manuscript_ok": None, "manuscript_why": "",
        # 稿号那一格
        "manuscript_id": _text(data.get("manuscript_id")).strip(),
        "manuscript_id_expected": "", "manuscript_id_ok": None,
        "manuscript_id_state": "", "manuscript_id_why": "",
    }

    if not target:
        why = (f"这一行没有 `{PROOF_SHA_KEY}` ⇒ 没有可比的那一版"
               "（不适用，不是「一致」）")
        out["proof_text_state"] = NOT_APPLICABLE
        out["proof_text_why"] = why
        out["manuscript_why"] = why
    elif not text.strip():
        out["proof_text_ok"] = False
        out["proof_text_state"] = DIRTY
        out["proof_text_why"] = ("行内 `proof_text` 是空的，而 `proof_sha256` 说有一版正文"
                                 " ⇒ 现行正文没落到行内")
    else:
        out["proof_text_ok"] = out["proof_text_sha"] == target
        out["proof_text_state"] = CONSISTENT if out["proof_text_ok"] else DIRTY
        out["proof_text_why"] = (
            "行内正文 sha 与 `proof_sha256` 相符" if out["proof_text_ok"]
            else "行内正文 sha 与 `proof_sha256` 不符（行内是另一版正文）")

    entry = _proofs_entry(data, pno)
    if entry is None:
        out["proofs_why"] = (f"`{PROOFS_KEY}` 里没有证明号 {pno} 的那一版"
                             "（不适用，不是「一致」）")
    else:
        out["proofs_text_sha"] = PR.proof_sha(_text(entry.get("text")))
        if not target:
            out["proofs_why"] = f"行上没有 `{PROOF_SHA_KEY}` ⇒ 这一版没有可比的目标"
        else:
            out["proofs_ok"] = out["proofs_text_sha"] == target
            out["proofs_why"] = (
                f"`{PROOFS_KEY}[{pno}]` 的正文 sha 与 `{PROOF_SHA_KEY}` 相符"
                if out["proofs_ok"] else
                f"`{PROOFS_KEY}[{pno}]` 的正文 sha 与 `{PROOF_SHA_KEY}` 不符")

    recorded = MP.recorded_manuscript(data, pno, root)
    out["manuscript_path"] = _text(recorded.get("path"))
    if not recorded.get("checked"):
        out["manuscript_state"] = UNKNOWN
        out["manuscript_why"] = _text(recorded.get("why")) or "逐路径稿记录读不出来"
    elif not out["manuscript_path"]:
        out["manuscript_state"] = NOT_APPLICABLE
        out["manuscript_why"] = (f"`manuscripts` 里没有证明号 {pno} 的稿"
                                 "（不适用，不是「一致」）")
    else:
        got = manuscript_proof_reading(root, out["manuscript_path"])
        out["manuscript_state"] = got["state"] if got["checked"] else UNKNOWN
        out["manuscript_proof_sha"] = got["proof_sha"]
        out["manuscript_byte_sha"] = got["byte_sha"]
        if not got["checked"]:
            out["manuscript_why"] = got["why"]
        elif got["state"] != DS.PROOF_PRESENT:
            out["manuscript_why"] = got["why"]
        elif not target:
            out["manuscript_why"] = f"行上没有 `{PROOF_SHA_KEY}` ⇒ 没有可比的目标"
        else:
            out["manuscript_ok"] = got["proof_sha"] == target
            out["manuscript_why"] = (
                f"`{out['manuscript_path']}` 的 `## 证明` 正文 sha 与 `{PROOF_SHA_KEY}` 相符"
                if out["manuscript_ok"] else
                f"`{out['manuscript_path']}` 的 `## 证明` 正文 sha 与 `{PROOF_SHA_KEY}` 不符")

    parsed = MFAM.parse(out["manuscript_path"]) if out["manuscript_path"] else {}
    out["manuscript_id_expected"] = _text(parsed.get("manuscript_id"))
    if not out["manuscript_path"]:
        out["manuscript_id_state"] = NOT_APPLICABLE
        out["manuscript_id_why"] = (f"`manuscripts` 里没有证明号 {pno} 的稿"
                                    " ⇒ 号无从取（不适用，不是「一致」）")
    elif not out["manuscript_id_expected"]:
        out["manuscript_id_state"] = UNKNOWN
        out["manuscript_id_why"] = (f"稿路径 `{out['manuscript_path']}` 的号解析不出来"
                                    " ⇒ 这一格没查成（不是「一致」）")
    else:
        out["manuscript_id_ok"] = out["manuscript_id"] == out["manuscript_id_expected"]
        out["manuscript_id_state"] = (CONSISTENT if out["manuscript_id_ok"] else DIRTY)
        out["manuscript_id_why"] = (
            f"`manuscript_id` 与 `proof_no` 指向的稿号相符"
            if out["manuscript_id_ok"] else
            f"`manuscript_id` 与 `proof_no` 指向的稿号不符："
            f"{out['manuscript_id'] or '（空）'} ≠ {out['manuscript_id_expected']}"
            f"（`{out['manuscript_path']}`）")
    return out


def _candidate_proof_texts(root: Any, row: Mapping[str, Any],
                           readings: Mapping[str, Any]) -> list[dict[str, Any]]:
    """能拿来对齐 `proof_sha256` 的候选正文（按优先级；每个都带它是哪一份、sha 多少）。

    候选只给"能用同一把尺算回 `proof_sha256`"的那几份：`proofs[proof_no]` 先，现行稿
    的 `## 证明` 后。两个都没有 ⇒ 空列表（调用方记 `unknown`，不猜）。
    """
    target = _text(readings.get("proof_sha256"))
    out: list[dict[str, Any]] = []
    pno = int(readings.get("proof_no") or 1)
    entry = _proofs_entry(dict(row or {}), pno)
    if entry is not None:
        text = _text(entry.get("text"))
        if text.strip():
            out.append({
                "text": text, "sha": PR.proof_sha(text),
                "source": f"`{PROOFS_KEY}[{pno}].text`",
                "basis": (f"`{PROOFS_KEY}[{pno}]` 的正文（它自己记的 sha="
                          f"{_text(entry.get('proof_sha256'))[:12] or '（空）'}…）"),
            })
    rel = _text(readings.get("manuscript_path"))
    if rel:
        got = manuscript_proof_reading(root, rel)
        if got["checked"] and got["state"] == DS.PROOF_PRESENT:
            body = _body_text(got)
            if body.strip():
                out.append({
                    "text": body, "sha": PR.proof_sha(body),
                    "source": f"`{rel}` 的 `## 证明`",
                    "basis": f"`{rel}` 的 `## 证明` 正文",
                })
    # 只有 sha 对得上的候选才写（先比 sha，再比谁先出现）。
    return [one for one in out if target and one["sha"] == target]


def plan_cell_fixes(root: Any, row: Mapping[str, Any], *,
                    cells: Sequence[str] = REPAIR_CELLS) -> dict[str, Any]:
    """这一行该改哪几格（纯计算，不动 `row`、不写盘）。

    返回 `{changes, unresolved, readings}`：

    - `changes`：`{stmt_id, cell, before, after, before_sha, after_sha, basis}` 逐格一条；
    - `unresolved`：该改而找不到可信目标的格（`{stmt_id, cell, why}`）—— 记下来，
      不猜；
    - `readings`：`row_cell_readings` 的原样读数（dry-run 的逐格依据）。
    """
    data = dict(row or {}) if isinstance(row, Mapping) else {}
    readings = row_cell_readings(root, data)
    sid = _text(readings.get("stmt_id"))
    out: dict[str, Any] = {"changes": [], "unresolved": [], "readings": readings}

    if PROOF_TEXT_CELL in cells and readings["proof_text_state"] == DIRTY:
        target = _text(readings.get("proof_sha256"))
        picked = _candidate_proof_texts(root, data, readings)
        if not picked:
            tried = []
            entry = _proofs_entry(data, int(readings["proof_no"]))
            if entry is not None:
                tried.append(f"`{PROOFS_KEY}[{readings['proof_no']}].text` 的正文 sha="
                             f"{PR.proof_sha(_text(entry.get('text')))[:12] or '（空）'}…")
            if _text(readings.get("manuscript_path")):
                tried.append(f"`{readings['manuscript_path']}` 的正文 sha="
                             f"{_text(readings.get('manuscript_proof_sha'))[:12] or '（读不到）'}…")
            out["unresolved"].append({
                "stmt_id": sid, "cell": PROOF_TEXT_CELL,
                "why": (f"没有任何候选正文的 sha 等于 `{PROOF_SHA_KEY}`={target[:12]}…"
                        f"（候选：{'；'.join(tried) or '一个都没有'}）⇒ 不猜，没改"),
            })
        else:
            best = picked[0]
            out["changes"].append({
                "stmt_id": sid, "cell": PROOF_TEXT_CELL,
                "before": _text(data.get("proof_text")), "after": best["text"],
                "before_sha": _text(readings.get("proof_text_sha")),
                "after_sha": best["sha"],
                "basis": (f"{best['basis']} 的正文 sha 与 `{PROOF_SHA_KEY}` 相符"
                          f"（{best['sha'][:12]}…）⇒ 用这一版替换行内正文"),
            })

    if MANUSCRIPT_ID_CELL in cells and readings["manuscript_id_state"] == DIRTY:
        out["changes"].append({
            "stmt_id": sid, "cell": MANUSCRIPT_ID_CELL,
            "before": _text(readings.get("manuscript_id")),
            "after": _text(readings.get("manuscript_id_expected")),
            "before_sha": "", "after_sha": "",
            "basis": (f"`proof_no={readings.get('proof_no')}` 指向 "
                      f"`{readings.get('manuscript_path')}` ⇒ 号从路径取 = "
                      f"{_text(readings.get('manuscript_id_expected'))}"),
        })
    elif MANUSCRIPT_ID_CELL in cells and readings["manuscript_id_state"] == UNKNOWN:
        out["unresolved"].append({
            "stmt_id": sid, "cell": MANUSCRIPT_ID_CELL,
            "why": _text(readings.get("manuscript_id_why")),
        })
    return out


def _write_rows(root: Path, store: Any, cells: Sequence[str],
                pending: list[tuple[str, list[dict[str, Any]]]],
                out: dict[str, Any]) -> None:
    """`apply` 的写盘半：一行一笔事务 + 写后逐格回读。

    事务内按主键重新读这一行、再跑一次 `plan_cell_fixes`（盘在两次读之间可能变过）；
    只有重算之后仍然"该改"才写。写后回读盘，只有盘上真是 `after` 才记 `written`，
    否则记 `unmoved` —— "事务返回了"不等于"盘上是那个样子"。
    """
    attempted: list[tuple[str, list[dict[str, Any]]]] = []
    for sid, _planned in pending:
        try:
            with store.tx("statements", actor="repair",
                          note=f"repair.cell:{sid}") as tx:
                got = SL.by_id(tx, stmt_id=sid)
                if not got.get("checked"):
                    err = got.get("error") or {}
                    raise RuntimeError(
                        f"`statements` 读不出来（{err.get('type') or '?'}: "
                        f"{err.get('message') or got.get('reason') or '?'}）")
                current = dict(got.get("row") or {})
                if not current:
                    out["unmoved"].append({
                        "stmt_id": sid,
                        "why": "事务里找不到这一行（两次读之间盘变过）⇒ 没动",
                    })
                    continue
                fresh = plan_cell_fixes(root, current, cells=cells)
                if not fresh["changes"]:
                    out["unmoved"].append({
                        "stmt_id": sid,
                        "why": "事务内重算已经一致（盘在两次读之间变过）⇒ 没动",
                    })
                    continue
                for change in fresh["changes"]:
                    current[str(change["cell"])] = change["after"]
                tx.upsert("statements", current, note=f"repair.cell:{sid}")
            attempted.append((sid, fresh["changes"]))
        except Exception as exc:  # noqa: BLE001 —— 一条写失败不许拖住其余行
            out["failed"].append({"stmt_id": sid, "why": f"{type(exc).__name__}: {exc}"})
    if not attempted:
        return
    rows, problem, error = SL.rows_of(store)
    if problem:
        for sid, _changes in attempted:
            out["unmoved"].append({
                "stmt_id": sid,
                "why": (f"写完之后再读盘失败（{error.get('type') or '?'}: "
                        f"{error.get('message') or problem}）⇒ 这一条是「没查成」，"
                        "不是「没动」"),
            })
        return
    disk = SL.index_by_id(rows or [])
    for sid, changes in attempted:
        on_disk = dict(disk.get(sid) or {})
        bad = [c for c in changes
               if _text(on_disk.get(str(c["cell"]))) != _text(c["after"])]
        if bad:
            out["unmoved"].append({
                "stmt_id": sid,
                "why": ("写完之后再读盘：" + "、".join(
                    f"{c['cell']} 还不是目标值" for c in bad) + " ⇒ 这一条没落到目标格"),
            })
            continue
        for change in changes:
            out["written"].append({
                "stmt_id": sid, "cell": change["cell"],
                "before": change["before"], "after": change["after"],
                "before_sha": change["before_sha"], "after_sha": change["after_sha"],
                "basis": change["basis"],
            })


def repair_cells(root: Any, store: Any, *,
                 cells: Iterable[str] = REPAIR_CELLS,
                 apply: bool = False) -> dict[str, Any]:
    """两个子动作的实现体：`repair --fix-proof-text` / `--fix-manuscript-id`。

    ## 读数（`--json` 原样给这个 dict）

    - `checked`：整张 `statements` 读出来了吗（读不出来 ⇒ `why`，两格都记 `unknown`）；
    - `rows`：扫了几行；`cells`：逐格的 `{dirty, consistent, not_applicable, unknown}`
      计数（四个档加起来 == `rows`，少一格就是"有几行没进读数"）；
    - `changes`：该改的逐格一条（dry-run 的"会动"，`stmt_id / cell / before / after /
      before_sha / after_sha / basis`）；
    - `unresolved`：该改而找不到可信目标的格（不猜、不改）；
    - `written` / `unmoved` / `failed`：`apply` 的写后回读三档；
    - `why`：整张表读不出来时的理由。

    ## 三态

    表读不出来 ⇒ `checked=False` + `why`（不是"0 行、两格都一致"）；逐行"没查成"
    （稿读不出来 / 记录坏）进 `cells[*].unknown` 与 `unresolved`，绝不折进 `consistent`。
    """
    want = tuple(c for c in cells if c in REPAIR_CELLS)
    root_p = Path(root) if _text(root).strip() else Path(_text(getattr(store, "root", "")))
    out: dict[str, Any] = {
        "checked": False, "state": UNKNOWN, "apply": bool(apply), "root": str(root_p),
        "cells_requested": list(want), "rows": 0,
        "cells": {name: {DIRTY: 0, CONSISTENT: 0, NOT_APPLICABLE: 0, UNKNOWN: 0}
                  for name in want},
        "changes": [], "unresolved": [], "written": [], "unmoved": [],
        "failed": [], "why": "",
    }
    if not want:
        out["why"] = "没指定要修哪一格（`--fix-proof-text` / `--fix-manuscript-id` 都没给）"
        return out
    if not _text(root_p).strip():
        out["why"] = "没给工作区根 ⇒ 台账读不出来（两格都没查成）"
        return out
    table = root_p / "data" / str(S.TABLES["statements"]["file"])
    if not table.is_file():
        out["why"] = f"`{table}` 不在盘上 ⇒ 这不像一个工作区（两格都没查成）"
        return out
    rows, problem, error = SL.rows_of(store)
    if problem:
        out["why"] = (f"`statements` 读不出来（{error.get('type') or '?'}: "
                      f"{error.get('message') or problem}）⇒ 两格都没查成")
        return out
    out["checked"] = True
    out["state"] = "checked"

    pending: list[tuple[str, list[dict[str, Any]]]] = []
    for row in rows or []:
        out["rows"] += 1
        planned = plan_cell_fixes(root_p, row, cells=want)
        readings = planned["readings"]
        for name in want:
            if name == PROOF_TEXT_CELL:
                state = _text(readings.get("proof_text_state")) or NOT_APPLICABLE
            else:
                state = _text(readings.get("manuscript_id_state")) or NOT_APPLICABLE
            bucket = out["cells"][name]
            bucket[state] = bucket.get(state, 0) + 1
        out["changes"].extend(planned["changes"])
        out["unresolved"].extend(planned["unresolved"])
        if planned["changes"]:
            pending.append((_text(readings.get("stmt_id")), planned["changes"]))
    if apply and pending:
        _write_rows(root_p, store, want, pending, out)
    return out
