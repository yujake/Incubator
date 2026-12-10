# -*- coding: utf-8 -*-
"""`repair --fix-claimed-ledger`：把「已认领、但编号台账没有覆盖行」那一半补上。

## 为什么需要这条命令（2026-12-10，真机 063 的根因 2）

`vsigns.bind_pending_claim` 是"这一签归哪条命题"的唯一写口：它只回写 pending 台账行上的
`statement_id` / `stmt_id` / `claimed_at`，不往编号台账（`verifications/<号>.jsonl`）落行。
产品正路上，认领与"按号记账"是同一次调用里做完的（`agent_v.core._claim_signed_for_statement`：
先认领、再按那一签的每一票落编号台账行）。

但认领这件事可以从别处先发生（真机 063：`fix-inherited-drift` 在
`2026-12-10T14:33:31` 把 `verifications/pending/ab82ef….jsonl` 的三票认领给了 000063），
而当时"按号记账"没有跟着做 —— 于是盘上留下半状态：

- pending 三票：已认领给 000063（u-000007/8/9，成立 3/3）；
- 编号台账 `verifications/000063.jsonl`：只有更早的两行（v-000001/000002），
  `ab82ef…` 这一版一行都没有。

这个半状态会让 B 的 `statement_scope_gate` 继续 blocked：闸只看编号台账里"命题层 fault
之后有没有 clean 行"，而这一版的三张 clean 票在编号台账上根本不存在。`verify_proof`
改前也补不上（判据问的是合并视图，已认领的 pending 行被算成"有覆盖行"，那一支被跳过）；
改后的判据问编号台账，于是 V 走一次送审就能补 —— 本命令是同一个补写的离线修复口，
给"不想再派一趟 V"或"V 那一趟跑不了"的场合用。

## 修法（补记账，不撤回认领）

两种处置里选"补记账"，理由是：

- 撤回认领要改 pending 台账行上的 `statement_id` / `claimed_at`，而认领是
  `bind_pending_claim` 写的、它没有"撤回"这个动作 —— 手改 pending 台账行不属任何产品写口；
- 补记账走的是产品自己的写路：`agent_v.core.write_claimed_sign_rows`（V 那一支用的同一个
  函数），不新判、不问模型、不动签块、不翻任何位。

逐组（一条命题 + 一份正文 sha）只做三件事：

1. 这一版在编号台账里已有覆盖行 ⇒ 跳过（幂等：修完再跑一次 0 变化）；
2. 没有覆盖行 ⇒ 从 pending 那一叠里按签文件挑出那一签的每一票
   （`agent_v.core.claimed_sign_tickets`：同一趟、轮号 1..need、行自己签得住）；
   票不齐 ⇒ 这一组记 `skipped`（不凭稿上那一行字造 3/3）；
3. 票齐了 ⇒ 取到这一版正文（pending 行点名的载体稿的 `## 证明`，或 `manuscripts/` 下
   按 sha 命中的那一份），复算 sha 必须等于组里的 sha，否则记 `unrecoverable`（不猜）。

## 读写

- dry-run（缺省）只读：`verifications/pending/**`、`verifications/<号>.jsonl`、
  `manuscripts/**`，一个字节都不写（连快照与账都不留）。
- `--apply` 先快照要动的编号台账文件（原字节 + sha256，落
  `data/repairs/claimed-ledger/<时间>/`），再逐组调同一个写函数（几行要么都落、要么都不落），
  写后逐组回读，并往 `data/repair-claimed-ledger.jsonl` 追加一行账。
- 没有「已认领但编号台账无覆盖行」的组 ⇒ `state=nothing_to_do`（查过了、没有可补的），
  不是失败、也不是"没查成"。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Mapping

from . import depsection as DS
from . import proofregistry as PR
from . import schema as S
from . import verifications as VR
from .proofhistoryrepair import _sha256_file

#: 修复账（工作区自己的账）：每跑一次 apply 追加一行 JSON。
REPAIR_LEDGER_REL = "data/repair-claimed-ledger.jsonl"
#: 写入前快照的落点：`<root>/data/repairs/claimed-ledger/<时间>/verifications/<号>.jsonl`。
REPAIR_SNAPSHOT_DIR = "data/repairs/claimed-ledger"
#: 找正文的第二来源（第一来源是 pending 行点名的载体稿）。
MANUSCRIPTS_DIR = "manuscripts"

#: 逐组的处置（三态不折平）。
WRITE = "would_write"
SKIPPED = "skipped"
UNRECOVERABLE = "unrecoverable"
COVERED = "covered"


def _text(value: Any) -> str:
    """把任意值读成文本（`None` 读成空串；本模块只做这一种归一）。"""
    return str(value or "")


def _body_for_sha(workspace: Path, *, sha: str, carrier: str) -> dict[str, Any]:
    """取这一版正文：先读 pending 行点名的载体稿，再扫 `manuscripts/` 按 sha 命中。

    返回 `{text, source, why}`：`text` 空 = 取不到（`why` 说清是哪一档，不猜）。
    判据只有一条：`proof_sha(text) == sha`（与写侧同一把尺 `proofregistry.proof_sha`）。

    `## 证明` 那一节要按 V 当初取正文的形态交出去 —— 去首尾空行（`strip("\\n")`），
    不是 `proof_body_reading` 原样那一段：后者带着小节自带的头尾空行（真机 063 的
    `b-proof-000001.md`：原样 6003 字算成 f9686773…，去首尾空行 6001 字才算回 ab82ef…），
    而 `proof_sha` 对"一段没有小节标题的正文"是按逐字节算的、不再替它归一。
    """
    tried: list[str] = []
    rel = _text(carrier).replace("\\", "/").strip()
    if rel:
        path = workspace / rel
        try:
            raw = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            tried.append(f"`{rel}` 读不出来（{type(exc).__name__}: {exc}）")
        else:
            body = _text(dict(DS.proof_body_reading(raw)).get("body")).strip("\n")
            if not body.strip():
                tried.append(f"`{rel}` 没有 `## 证明` 那一节")
            elif PR.proof_sha(body) == sha:
                return {"text": body, "source": f"载体稿 `{rel}` 的 `## 证明`", "why": ""}
            else:
                tried.append(f"`{rel}` 的 `## 证明` sha 不是这一版"
                             f"（{PR.proof_sha(body)[:12]}…）")
    base = workspace / MANUSCRIPTS_DIR
    if base.is_dir():
        for path in sorted(base.rglob("*.md")):
            try:
                raw = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            body = _text(dict(DS.proof_body_reading(raw)).get("body")).strip("\n")
            if body.strip() and PR.proof_sha(body) == sha:
                return {"text": body,
                        "source": f"`{path.relative_to(workspace).as_posix()}` 的 `## 证明`",
                        "why": ""}
        tried.append(f"`{MANUSCRIPTS_DIR}/` 下没有 `## 证明` 算回 {sha[:12]}… 的稿")
    return {"text": "", "source": "", "why": "；".join(tried) or "没有可读的载体"}


def _plan_group(workspace: Path, *, sid: str, sha: str,
                rows: list[dict[str, Any]]) -> dict[str, Any]:
    """一组（命题 + 正文 sha）的处置与读数（只读，不写盘）。"""
    from .agent_v import core as VC

    anchor = rows[-1]
    need = int(VR.SIGN_STREAK_NEED)
    out: dict[str, Any] = {
        "statement_id": sid, "proof_sha256": sha, "rows": len(rows),
        "state": SKIPPED, "votes": 0, "manuscript": "", "text_chars": 0,
        "source": "", "why": "",
    }
    evidence = dict(VR._claimed_pending_evidence(workspace, statement_id=sid, sha=sha) or {})
    passes = [dict(r) for r in (evidence.get("passes") or ()) if isinstance(r, Mapping)]
    if not passes:
        passes = list(rows)
    picked = VC.claimed_sign_tickets(workspace, sha=sha, passes=passes, need=need)
    out["votes"] = len(picked)
    if not picked:
        out["why"] = (f"这一版在 pending 台账里凑不出 1..{need} 票（同一趟、同一轮号、"
                      "行自己签得住）⇒ 不凭稿上那一行字造 3/3")
        return out
    raw_no = anchor.get("proof_no")
    no = VR.as_proof_no(raw_no) if str(raw_no or "").strip() else int(VR.DEFAULT_PROOF_NO)
    if not no:
        out["why"] = f"`proof_no` 认不出（{raw_no!r}）⇒ 不猜这一版是哪一条证明"
        return out
    out["proof_no"] = no
    carrier = _text(anchor.get("manuscript") or anchor.get("object_path"))
    out["manuscript"] = carrier
    body = _body_for_sha(workspace, sha=sha, carrier=carrier)
    if not body.get("text"):
        out["state"] = UNRECOVERABLE
        out["why"] = (f"取不到这一版正文的字节（{body.get('why')}）⇒ 不拿最像的那一份顶替")
        return out
    out.update(state=WRITE, source=_text(body.get("source")),
               text_chars=len(_text(body.get("text"))),
               verdict=VR.read_verdict(anchor), ledger=_text(evidence.get("ledger")),
               _body=_text(body.get("text")), _passes=passes)
    return out


def _public(one: Mapping[str, Any]) -> dict[str, Any]:
    """一组读数里能进账/进 JSON 的那几格（正文与整叠行不落账）。"""
    return {key: one.get(key) for key in
            ("statement_id", "proof_sha256", "state", "votes", "manuscript",
             "text_chars", "source", "why", "proof_no", "verdict", "ledger")
            if key in one}


def _snapshot(workspace: Path, sids: list[str]) -> dict[str, Any]:
    """写入前快照：把这次可能动的编号台账文件原字节拷进 `data/repairs/claimed-ledger/`。

    返回 `{dir, files: [{path, present, sha256, snapshot}]}`。快照失败直接抛：
    宁可这一趟不写。
    """
    stamp = S.now_iso().replace(":", "").replace("+", "_")
    base = workspace / REPAIR_SNAPSHOT_DIR / stamp
    out: dict[str, Any] = {"dir": base.relative_to(workspace).as_posix(), "files": []}
    for sid in sorted(set(sids)):
        path = VR.verification_ledger_path(workspace, sid)
        rel = path.relative_to(workspace).as_posix() if path.is_relative_to(workspace) \
            else str(path)
        one = {"path": rel, "present": path.is_file(), "sha256": "", "snapshot": ""}
        if path.is_file():
            payload = path.read_bytes()
            dest = base / "verifications" / path.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(payload)
            got = _sha256_file(dest)
            if got != hashlib.sha256(payload).hexdigest():
                raise OSError(f"快照写完回读不一致：{dest}（这一趟不写盘）")
            one.update(sha256=got, snapshot=dest.relative_to(workspace).as_posix())
        out["files"].append(one)
    return out


def _append_ledger(workspace: Path, entry: Mapping[str, Any]) -> str:
    """把这一趟的修复账追加一行（JSONL；换行固定 `\\n`）。"""
    path = workspace / REPAIR_LEDGER_REL
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(dict(entry), ensure_ascii=False, sort_keys=True,
                            default=str) + "\n")
    return REPAIR_LEDGER_REL


def _apply_group(workspace: Path, store: Any, one: dict[str, Any]) -> dict[str, Any]:
    """把一组计划落成编号台账行，并写后回读（返回这一组的处置读数）。"""
    from .agent_v import core as VC

    sid = _text(one.get("statement_id"))
    sha = _text(one.get("proof_sha256"))
    anchor_rows = one.get("_passes") or []
    anchor = dict(anchor_rows[-1]) if anchor_rows else {}
    actor = _text(anchor.get("verifier")) or VC.DEFAULT_VERIFIER
    block = {"need": int(VR.SIGN_STREAK_NEED), "streak": int(one.get("votes") or 0),
             "verdict": _text(one.get("verdict")) or "成立",
             "proof_sha256": sha}
    wrote = dict(VC.write_claimed_sign_rows(
        workspace, store, actor,
        sid=sid, no=int(one.get("proof_no") or VR.DEFAULT_PROOF_NO),
        text=_text(one.get("_body")), manuscript=_text(one.get("manuscript")),
        sha=sha, block=block, defect_scope="",
        stack={"passes": list(one.get("_passes") or [])},
        ledger=_text(one.get("ledger"))) or {})
    if wrote.get("failed"):
        return dict(_public(one), state="failed",
                    why=_text((wrote.get("failed") or {}).get("detail")))
    if wrote.get("skipped"):
        return dict(_public(one), state=SKIPPED,
                    why="写侧说这一版凑不出 1..need 票（与计划不一致）⇒ 一行都没写")
    rows = list(wrote.get("rows") or [])
    # 写后回读：编号台账上真的多了这些覆盖行才算写成（不信返回值，信盘）。
    covered = [r for r in rows if str(r.get("verification_id") or "")]
    expected = int(one.get("votes") or 0)
    if len(covered) != expected:
        return dict(_public(one), state="failed",
                    why=f"写后回读：落了 {len(covered)} 行、期望 {expected} 行")
    return dict(_public(one), state="written", rows_written=len(covered),
                verification_id=str(wrote.get("verification_id") or ""))


def repair_claimed_ledger(root: Any, store: Any, *, apply: bool = False,
                          statement_id: str = "") -> dict[str, Any]:
    """`repair --fix-claimed-ledger` 的实现体（缺省 dry-run）。

    ## 读数（`--json` 原样给这个 dict）

    - `checked`：pending 台账读到了吗（读不出来 ⇒ False，不折成"没有可补的"）；
    - `state`：`checked` / `nothing_to_do` / `applied` / `failed`；
    - `pending_rows` / `claimed_groups` / `covered`：扫了几行、几组已认领、几组已有覆盖行；
    - `groups`：逐组读数（`state` ∈ would_write / skipped / unrecoverable / covered /
      written / failed，带 `votes` / `manuscript` / `source` / `why`）；
    - `would_write` / `written`：会补几行 / 已补几行；
    - `snapshot` / `ledger`：写入前快照的落点与修复账的落点（dry-run 都为空）；
    - `problems` / `why`：读不出来的行与这一趟的总理由。
    """
    workspace = Path(str(root or "")).expanduser().resolve()
    out: dict[str, Any] = {
        "checked": False, "state": "unknown", "apply": bool(apply),
        "root": str(workspace), "statement_id": _text(statement_id),
        "pending_rows": 0, "claimed_groups": 0, "covered": 0,
        "groups": [], "would_write": 0, "written": 0,
        "snapshot": {}, "ledger": "", "problems": [], "why": "",
    }
    if not str(root or "").strip():
        out["why"] = "没给工作区根 ⇒ 这一问没查成（不是「没有可补的」）"
        return out
    if not workspace.is_dir():
        out["why"] = f"`{workspace}` 不是目录 ⇒ 没查成"
        return out
    want = _text(statement_id).strip()
    try:
        rows, pending_bad = VR.pending_rows(workspace)
    except Exception as exc:  # noqa: BLE001 —— 读不出来 = 没查成，不许当成"没有可补的"
        out["why"] = f"pending 台账读不出来（{type(exc).__name__}: {exc}）⇒ 没查成"
        return out
    out["checked"] = True
    out["problems"] = [str(b) for b in (pending_bad or [])]
    out["pending_rows"] = len(rows)
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in rows:
        sid = _text(row.get("stmt_id") or row.get("statement_id")).strip()
        sha = _text(row.get("proof_sha256")).strip().lower()
        if not sid or not sha:
            continue
        if want and sid != want:
            continue
        grouped.setdefault((sid, sha), []).append(dict(row))
    out["claimed_groups"] = len(grouped)
    if out["problems"] and not grouped:
        out["checked"] = False
        out["why"] = ("pending 台账有读不出来的行、也一组已认领的都没读到 ⇒ 判不了有没有"
                      "可补的（没查成，不是「没有可补的」）")
        return out
    plans: list[dict[str, Any]] = []
    for (sid, sha) in sorted(grouped):
        if VR.numbered_ledger_row_for_sha(workspace, sid, sha):
            out["covered"] += 1
            out["groups"].append({"statement_id": sid, "proof_sha256": sha,
                                  "rows": len(grouped[(sid, sha)]),
                                  "state": COVERED,
                                  "why": "编号台账已有覆盖这一版正文的行 ⇒ 不用补（幂等）"})
            continue
        one = _plan_group(workspace, sid=sid, sha=sha, rows=grouped[(sid, sha)])
        out["groups"].append(_public(one))
        if one.get("state") == WRITE:
            plans.append(one)
    out["would_write"] = sum(int(one.get("votes") or 0) for one in plans)
    if not plans:
        out["state"] = "nothing_to_do"
        out["why"] = ("没有「已认领但编号台账无覆盖行」的组 ⇒ 没有可补的"
                      if grouped else "pending 台账里没有已认领给任何命题的行 ⇒ 没有可补的")
        if out["problems"]:
            out["why"] += f"（另有 {len(out['problems'])} 行读不出来，见 problems）"
        return out
    out["state"] = "dry_run" if not apply else "applied"
    if not apply:
        out["why"] = (f"{len(plans)} 组待补：账上会多 {out['would_write']} 行"
                      "（dry-run 一个字节都不写）")
        return out
    sids = [_text(one.get("statement_id")) for one in plans]
    try:
        out["snapshot"] = _snapshot(workspace, sids)
    except OSError as exc:
        out["checked"] = False
        out["state"] = "failed"
        out["why"] = f"快照没写成（{type(exc).__name__}: {exc}）⇒ 一个字节都不写"
        return out
    after: list[dict[str, Any]] = []
    for one in plans:
        got = _apply_group(workspace, store, one)
        after.append(got)
        if got.get("state") == "written":
            out["written"] += int(got.get("rows_written") or 0)
    plan_keys = {(_text(one.get("statement_id")), _text(one.get("proof_sha256")))
                 for one in plans}
    out["groups"] = [g for g in out["groups"]
                     if (g.get("statement_id"), g.get("proof_sha256")) not in plan_keys]
    out["groups"].extend(after)
    out["ledger"] = _append_ledger(workspace, {
        "at": S.now_iso(), "command": "repair --fix-claimed-ledger",
        "root": str(workspace), "statement_id": want,
        "snapshot": out.get("snapshot", {}),
        "after": after,
        "written_rows": out["written"],
    })
    failed = [g for g in after if g.get("state") != "written"]
    out["state"] = "failed" if failed else "applied"
    out["why"] = (f"补了 {out['written']} 行（{len(after) - len(failed)} 组成）"
                  if not failed else
                  f"补了 {out['written']} 行；有 {len(failed)} 组没补成（见 groups）")
    return out


def repair_claimed_ledger_lines(out: Mapping[str, Any]) -> list[str]:
    """`repair --fix-claimed-ledger` 的人读读数（判定全在 :func:`repair_claimed_ledger`）。

    抬头按三态给，不许把「没有可补的」印成「已写盘」：`nothing_to_do` 这一档即使带了
    `--apply` 也是一个字节都没写（没有任何组需要补），照 `applied` 的抬头印会让读的人
    以为这一趟动过盘 —— 三态纪律在这一行上同样成立。
    """
    if not out.get("checked"):
        return ["[fix-claimed-ledger] 没查成（一个字节都没写）："] + [
            f"  - {one}" for one in (out.get("problems") or [])] + [
            f"  - {out.get('why') or '（没有理由）'}"]
    if str(out.get("state") or "") == "nothing_to_do":
        head = "[fix-claimed-ledger] 查成了：没有可补的（一个字节都没写）"
    else:
        head = ("[fix-claimed-ledger] 已写盘" if out.get("apply")
                else "[fix-claimed-ledger] 试运行（没有写盘）")
    lines = [f"{head}：pending 台账 {out.get('pending_rows', 0)} 行，已认领 "
             f"{out.get('claimed_groups', 0)} 组，编号台账已有覆盖行 "
             f"{out.get('covered', 0)} 组；"
             f"会补 {out.get('would_write', 0)} 行 / 已补 {out.get('written', 0)} 行（{out.get('state')}）"]
    for one in out.get("groups") or []:
        if one.get("state") == COVERED:
            continue
        lines.append(
            f"  - stmt:{one.get('statement_id')} sha={_text(one.get('proof_sha256'))[:12]}… "
            f"{one.get('state')}（{one.get('votes', 0)} 票，"
            f"{one.get('text_chars', 0)} 字）"
            + (f"：{one.get('why')}" if one.get("why") else ""))
    snap = dict(out.get("snapshot") or {})
    if snap.get("dir"):
        lines.append(f"  写入前快照：{snap.get('dir')}"
                     f"（{len(snap.get('files') or [])} 份台账原字节 + sha256）")
    if out.get("ledger"):
        lines.append(f"  修复账：{out.get('ledger')}（已追加一行）")
    if out.get("why"):
        lines.append(f"  理由：{out.get('why')}")
    for one in (out.get("problems") or []):
        lines.append(f"  ! {one}")
    return lines
