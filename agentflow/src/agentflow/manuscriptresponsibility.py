# -*- coding: utf-8 -*-
"""写权责任链：收工转交、无主登记、活实例认领（2026-12-13）。

业主口径（逐字）：「真机上出现的那些问题是坏的，如果角色各自负责，不会出现无主的稿」
与「B 只能增加 B 稿进责任面，F 只能追加 F 稿进责任面等等，不能乱掉」。

三条写路：`hand_over_claims_for`（收工先转交给同族活实例，没有才标 orphaned 并开
义务，跨族不许）、`adopt_claim`（活实例接手合法、真实、同族、无活主的稿）、
`adoptable_readings`（只读：哪些稿可由活实例接手，不自动认领）。

`release_claims_for` 仍只给"刚写下那一格的回滚"，不是收工处置；收工直接释放会把稿
放成没有活主，责任链断在那里。转交 / 认领与释放共用同一把锁、同一份
`runs/manuscript-claims.json`，本模块不造第二份账。

四类受控拒（`adopt_family_forbidden` / `adopt_held_by_live_owner` /
`adopt_manuscript_not_real` / `handover_no_same_family_peer`）都在写口里判，拒时
claims / 审计台账一个字节都不写；拒信四件事齐：码、为什么（点名角色 / 家族 / 实例
出生号 / 名册名 / 状态）、下一步、不写这件事本身。
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Mapping, Sequence

from . import manuscriptfamily as _MFAM

#: 认领的审计台账（append-only）：`runs/manuscript-claim-adoptions.jsonl`。
ADOPTIONS_REL = "runs/manuscript-claim-adoptions.jsonl"
#: 无主稿义务项的幂等键前缀（板项的 `input_key`）。
ORPHAN_OBLIGATION_PREFIX = "manuscript-orphan@"
#: 转交叫醒项的幂等键前缀（板项的 `input_key`）。
HANDOVER_WAKE_PREFIX = "manuscript-handover@"

#: 四类模型面受控拒码（登记在 `errorstats.CODE_TABLE`，出处指本文件的产出符号）。
ADOPT_FAMILY_FORBIDDEN = "adopt_family_forbidden"
ADOPT_HELD_BY_LIVE_OWNER = "adopt_held_by_live_owner"
ADOPT_MANUSCRIPT_NOT_REAL = "adopt_manuscript_not_real"


def _ids() -> Any:
    """惰性取 `manuscriptids`（本模块被 `manuscriptids` 末尾导入，模块级导入会成环）。"""
    from . import manuscriptids as _MID

    return _MID


def _role_families(role: Any) -> tuple[str, ...]:
    """这个角色能承接的手稿族（唯一表在 `manuscriptproducers.ROLE_FAMILIES`）。"""
    from . import manuscriptproducers as _MP

    return tuple(_MP.ROLE_FAMILIES.get(str(role or "").strip(), ()))


def _producer_role(family: Any) -> str:
    """这一族的产出角色（反向表由 `ROLE_FAMILIES` 派生，不另写一份）。"""
    from . import manuscriptproducers as _MP

    return str(_MP.PRODUCER_OF_FAMILY.get(str(family or ""), ""))


def _who(holder: Mapping[str, Any] | None) -> dict[str, Any]:
    """一格 holder 的身份读数（链与 adopted_from / handed_over_from 共用同一形状）。"""
    raw = dict(holder or {})
    return {"owner": str(raw.get("owner") or ""),
            "role": str(raw.get("role") or ""),
            "instance_code": str(raw.get("instance_code") or ""),
            "task_id": str(raw.get("task_id") or ""),
            "at": str(raw.get("at") or "")}


def _same_code(left: Any, right: Any) -> bool:
    """两个实例级绝对编码是不是同一个（复用 `identity.same_task` 的唯一判据）。"""
    from . import identity as _ID

    try:
        return _ID.same_task(left, right) == "same"
    except Exception:  # noqa: BLE001 —— 判不了 ⇒ 不当成同一个
        return False


def _state_word(status: Any) -> str:
    """持有者的三档人话：flying（在飞）/ standby（在板上没跑）/ done（终态）。"""
    from .conductor import TERMINAL_STATUSES, UNFINISHED_STATUSES

    text = str(status or "")
    if text in TERMINAL_STATUSES:
        return "done"
    if text in ("pending", "blocked", "paused", "waiting"):
        return "standby"
    if text in UNFINISHED_STATUSES:
        return "flying"
    return "unknown"


def _holder_state(store: Any, holder: Mapping[str, Any] | None) -> dict[str, Any]:
    """这一格现在还有没有活主（认领与转交共用的唯一活主判据）。

    `state` 六档：`unattributed` / `released` / `orphaned` / `terminal` /
    `holder_absent` / `live`；`checked=False` 只出现在"台账读不出来"那一档。
    """

    from .conductor import UNFINISHED_STATUSES

    raw = dict(holder or {})
    code = str(raw.get("instance_code") or "").strip()
    tid = str(raw.get("task_id") or "").strip()
    out: dict[str, Any] = {
        "checked": True, "live": False, "state": "", "owner": str(raw.get("owner") or ""),
        "code": code, "task_id": tid,
        "roster_name": str(raw.get("roster_name") or raw.get("instance") or ""),
        "status": "", "state_word": "", "why": "",
    }
    if not raw or (not out["owner"] and not code and not tid):
        out.update(state="unattributed",
                   why="这一格没有登记（或登记没有可判定的持有者）⇒ 认不出活主")
        return out
    if str(raw.get("released_at") or "").strip():
        out.update(state="released",
                   why=f"已释放（{raw.get('released_at')}，"
                       f"{raw.get('released_why') or '未记原因'}）")
        return out
    if str(raw.get("orphaned_at") or "").strip():
        out.update(state="orphaned",
                   why=f"已标无主（{raw.get('orphaned_at')}，"
                       f"{raw.get('orphaned_why') or '未记原因'}）")
        return out
    if store is None:
        out.update(checked=False, state="unknown",
                   why="没有 store ⇒ 判不了这一格的持有者还在不在飞（fail-closed）")
        return out
    try:
        rows = [dict(r) for r in store.rows("tasks")]
    except Exception as exc:  # noqa: BLE001 —— 读不出来是"没查成"
        out.update(checked=False, state="unknown",
                   why=f"`tasks` 读不出来（{type(exc).__name__}: {exc}）⇒ 判不了活主")
        return out
    by_task = {str(r.get("task_id") or ""): r for r in rows}
    row = by_task.get(tid) if tid else None
    if row is not None:
        status = str(row.get("status") or "")
        out.update(status=status, state_word=_state_word(status),
                   roster_name=out["roster_name"] or str(row.get("instance") or ""))
        if status in UNFINISHED_STATUSES and not str(row.get("kind") or ""):
            out.update(live=True, state="live",
                       why=f"持有者 {tid}（{row.get('role')}）还在飞（{status}）")
            return out
    if code:
        for other in rows:
            if str(other.get("kind") or ""):
                continue
            if str(other.get("status") or "") not in UNFINISHED_STATUSES:
                continue
            try:
                from . import identity as _ID

                got = _ID.absolute_identity(
                    store, str(other.get("role") or ""),
                    task_id=str(other.get("task_id") or ""),
                    instance=str(other.get("instance") or "") or None)
            except Exception:  # noqa: BLE001 —— 判不了这一行，不外推
                continue
            if str(got.get("instance_code") or "") == code:
                status = str(other.get("status") or "")
                out.update(live=True, state="live", status=status,
                           state_word=_state_word(status),
                           task_id=str(other.get("task_id") or ""),
                           why=f"同一实例还有在飞的一趟 {other.get('task_id')}")
                return out
    if row is not None:
        status = str(row.get("status") or "")
        out.update(state="terminal", status=status, state_word=_state_word(status),
                   why=(f"持有者 {tid}（{row.get('role')}）已终态"
                        f"（{status} / {row.get('outcome') or '无 outcome'}）"))
        return out
    if code:
        out.update(state="holder_absent", state_word="done",
                   why=f"持有实例码 {code} 没有在飞的行，"
                       f"台账里也没有 {tid or '台账号'} ⇒ 不是活主")
        return out
    out.update(state="unattributed",
               why="登记没有实例码/台账号 ⇒ 认不出活主（不是「有活主」）")
    return out


def _manuscript_file(root: Any, rel: str) -> dict[str, Any]:
    """一份稿的盘上读数：`{checked, exists, readable, sha256, proof_sha256, text, why}`。"""
    path = Path(str(_ids()._root_of(root))) / rel
    out: dict[str, Any] = {"checked": True, "exists": False, "readable": False,
                           "sha256": "", "proof_sha256": "", "text": "", "why": ""}
    if not path.is_file():
        out["why"] = f"`{rel}` 不在盘上"
        return out
    out["exists"] = True
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        out.update(checked=False,
                   why=f"`{rel}` 的正文读不出来（{type(exc).__name__}: {exc}）")
        return out
    out.update(readable=True, text=text,
               sha256=hashlib.sha256(text.encode("utf-8")).hexdigest())
    try:
        from . import proofregistry as _PR

        out["proof_sha256"] = str(_PR.proof_sha(text) or "")
    except Exception:  # noqa: BLE001 —— 正文 sha 只是读数，算不出不改变"可读"
        out["proof_sha256"] = ""
    return out


def _append_audit(root: Any, row: Mapping[str, Any]) -> str:
    """把这一笔追加到认领台账；写不进去返回问题串（不抛）。"""
    path = Path(str(_ids()._root_of(root))) / ADOPTIONS_REL
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(dict(row), ensure_ascii=False, default=str) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
    except OSError as exc:  # noqa: BLE001 —— 留痕失败如实报，不改变已落盘的登记
        return f"{type(exc).__name__}: {exc}"
    return ""


def _append_event_audit(root: Any, rows: Sequence[Mapping[str, Any]]) -> str:
    """转交 / 无主事件追加到释放台账（同一份事件账，不造第二份）。"""
    if not rows:
        return ""
    from .manuscriptclaims import RELEASES_REL

    path = Path(str(_ids()._root_of(root))) / RELEASES_REL
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8", newline="\n") as fh:
            for row in rows:
                fh.write(json.dumps(dict(row), ensure_ascii=False, default=str) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
    except OSError as exc:  # noqa: BLE001 —— 留痕失败如实报，不改变已落盘的登记
        return f"{type(exc).__name__}: {exc}"
    return ""


def _acquire_gate(root: Any) -> tuple[Any, str]:
    """拿跨进程写锁；拿不到返回 `(None, 理由)`（判不了 ≠ 可以写）。"""
    mid = _ids()
    lock_path = mid.claims_path(root).with_name(mid.claims_path(root).name + ".lock")
    try:
        from filelock import FileLock, Timeout

        lock_path.parent.mkdir(parents=True, exist_ok=True)
        gate = FileLock(str(lock_path), timeout=10.0)
        gate.acquire()
    except Timeout:
        return None, (f"`{mid.CLAIMS_REL}` 的写锁等不到（另一个写者卡住了）⇒ "
                      "这一格没查成（不是「没有占用」）")
    except OSError as exc:
        return None, (f"`{mid.CLAIMS_REL}` 的写锁建不出来（{type(exc).__name__}: "
                      f"{exc}）⇒ 这一格没查成（不是「没有占用」）")
    return gate, ""


def _release_gate(gate: Any) -> None:
    """放下写锁（放不下不改变本笔已落盘的结论）。"""
    try:
        gate.release()
    except Exception:  # noqa: BLE001 —— 释放失败不改变本笔结论
        pass


def _refusal(code: str, why: str, **extra: Any) -> dict[str, Any]:
    """受控拒的统一形状：码、为什么、下一步都在 `why` 正文里，一个字节都不写。"""
    out: dict[str, Any] = {"checked": True, "ok": False, "state": "refused",
                           "refused": str(code), "kind": str(code), "why": str(why)}
    out.update(extra)
    return out


def adoptable_readings(root: Any, *, store: Any = None) -> dict[str, Any]:
    """哪些稿现在可以被活实例接手（只读；S2/S4 的 `adoptable` 一格）。

    逐条给 `{rel, family, manuscript_id, sha256, proof_sha256, state, holder, why}`：
    `sha256` 是整份稿的字节 sha，`proof_sha256` 是 `## 证明` 那一节正文的 sha
    （与签同一把尺）。只列合法且真实存在、正文可读、且没有活主的稿 —— 与
    :func:`adopt_claim` 的准入面逐条同源，不另写一套判据。
    """
    mid = _ids()
    out: dict[str, Any] = {"checked": True, "rows": [], "count": 0, "why": ""}
    claims, ok = mid._read_claims(root)
    if not ok:
        out.update(checked=False,
                   why=(f"`{mid.CLAIMS_REL}` 读不出来 ⇒ adoptable 这一格没查成"
                        "（不是「没有可接手的稿」）"))
        return out
    rows: list[dict[str, Any]] = []
    for rel, holder in sorted(claims.items()):
        if not isinstance(holder, Mapping) or str(holder.get("purpose") or ""):
            continue
        shape = _MFAM.classify_manuscript(rel)
        if str(shape.get("tier") or "") != _MFAM.TIER_FAMILY:
            continue
        family = str(shape.get("family") or "")
        if not family:
            continue
        got = _manuscript_file(root, rel)
        if not (got.get("checked") and got.get("readable")):
            continue
        state = _holder_state(store, holder)
        if not state.get("checked") or state.get("live"):
            continue
        if str(state.get("state") or "") == "unknown":
            continue
        rows.append({"rel": rel, "family": family,
                     "manuscript_id": str(shape.get("manuscript_id") or ""),
                     "sha256": str(got.get("sha256") or ""),
                     "proof_sha256": str(got.get("proof_sha256") or ""),
                     "state": str(state.get("state") or ""),
                     "holder": _who(holder), "why": str(state.get("why") or "")})
    out.update(rows=rows, count=len(rows),
               why=("没有可接手的稿（每一格都有活主 / 没有真实可读的稿）" if not rows
                    else f"{len(rows)} 份稿可由活实例接手（逐条见 rows）"))
    return out


def adopt_claim(root: Any, rel: Any, *, owner: Any, task_id: Any, role: Any, why: Any,
                evidence: Any = "", instance_code: Any = "", instance: Any = "",
                store: Any = None, identity: Mapping[str, Any] | None = None,
                leaving_code: Any = "", leaving_task: Any = "") -> dict[str, Any]:
    """把一个活实例的写权认领到一份合法、真实存在、且没有活主的稿上。

    ## 准入（缺一不可，全部在写口里判，不靠调用方自觉）

    1. `rel` 必须是 `manuscripts/<角色>/` 下某一族的规范名，六位稿号合法；
    2. 文件真的在盘上、正文能按 UTF-8 读出来；
    3. 调用者角色的允许族（`manuscriptproducers.ROLE_FAMILIES`）包含这一族 ——
       B 只能接 `b-proof`，F 只能接 `f-proof`，E 接 `e-proof` / `e-num`；
    4. 这一格现在没有活主：无登记 / 已释放 / 已标无主 / 持有者已终态 /
       持有实例已不在台账里。活主一律受控拒，拒信点名它归谁。

    ## 写什么

    `runs/manuscript-claims.json` 的裸 `rel` 键（写者登记，不是 `intake:` 命名空间）
    换成调用者的 `owner` / `task_id` / `instance_code`，并记 `adopted_from`（上一任
    holder；无登记时 `{}`）、`adopt_state`、`chain`（上一任 → 本任）、`why` /
    `evidence` / `at` / `sha256` / `family`。另追加一行 `ADOPTIONS_REL`。

    反真空：把活主判定摘掉（改成谁都许认领）⇒ `adopt_held_by_live_owner` 那条判据
    必红；把角色⇒族检查摘掉 ⇒ 三条跨族负控必红。
    """
    mid = _ids()
    rel_txt = str(rel or "").strip().replace("\\", "/")
    role_txt = str(role or "").strip()
    owner_txt = str(owner or "").strip()
    why_txt = str(why or "").strip()
    code = str(instance_code or dict(identity or {}).get("instance_code") or "").strip()
    task_txt = str(task_id or "").strip()
    shape = _MFAM.classify_manuscript(rel_txt)
    family = str(shape.get("family") or "")
    manuscript_id = str(shape.get("manuscript_id") or "")
    if str(shape.get("tier") or "") != _MFAM.TIER_FAMILY or not family:
        return _refusal(
            ADOPT_MANUSCRIPT_NOT_REAL,
            (f"受控拒（{ADOPT_MANUSCRIPT_NOT_REAL}）：{rel_txt or '（空路径）'} 不是 "
             f"`manuscripts/<角色>/` 下任何手稿族的规范名（tier={shape.get('tier') or '?'}，"
             f"family={family or '?'}）⇒ 它不是一份真实存在的手稿，不能认领。"
             "下一步：先用 `manuscripts.list` / `fs.list` 看现有的稿；稿还没落就让它"
             "的产出方按自己的写口落稿，不要对历史名 / 别的目录写 claim"),
            rel=rel_txt)
    if not mid.is_manuscript_id(manuscript_id):
        return _refusal(
            ADOPT_MANUSCRIPT_NOT_REAL,
            (f"受控拒（{ADOPT_MANUSCRIPT_NOT_REAL}）：`{rel_txt}` 的稿号字段 "
             f"{manuscript_id!r} 不是合法的六位手稿号（族 {family}）⇒ 不能认领。"
             "下一步：用规范名 `manuscripts/<角色>/<族>-<六位号>.md`；号由产出方的"
             "号源发，不要自己拼一个"), rel=rel_txt, family=family,
            manuscript_id=manuscript_id)
    canonical = mid.canonical_rel(manuscript_id, family=family)
    if canonical != rel_txt:
        return _refusal(
            ADOPT_MANUSCRIPT_NOT_REAL,
            (f"受控拒（{ADOPT_MANUSCRIPT_NOT_REAL}）：`{rel_txt}` 不是这一族的规范路径"
             f"（规范名是 `{canonical or '（拼不出）'}`）⇒ 不能认领。"
             "下一步：按规范名重试；非规范名的历史档要先迁移成规范名。"),
            rel=rel_txt, family=family, manuscript_id=manuscript_id,
            canonical=canonical)
    allowed = _role_families(role_txt)
    if not allowed or family not in allowed:
        producer = _producer_role(family) or "产出这一族的角色"
        allowed_text = "、".join(allowed) if allowed else "（没有登记任何手稿族）"
        return _refusal(
            ADOPT_FAMILY_FORBIDDEN,
            (f"受控拒（{ADOPT_FAMILY_FORBIDDEN}）：你是 {role_txt or '（没有角色）'}，"
             f"这份稿是 {family}（`{rel_txt}`），而 {role_txt or '这个角色'} 只能接 "
             f"{allowed_text} ⇒ 不能跨族认领。下一步：让 {producer} 自己去 adopt 这一份"
             f"（或者由它把稿转交给同族的活实例）；跨族接手会打乱责任面，"
             "写口不会替你把这一格记到别的角色名下"),
            rel=rel_txt, family=family, role=role_txt, allowed=list(allowed))
    if not owner_txt:
        return _refusal(
            ADOPT_FAMILY_FORBIDDEN,
            ("受控拒（adopt_family_forbidden）：这一笔没有写者身份（owner 为空）⇒ "
             "认领会写出一条没有主人的登记，不能落。下一步：经角色动作面调用，"
             "让身份从调用上下文现读（工具面会挂上台账号 / 实例标签）"), rel=rel_txt)
    got_file = _manuscript_file(root, rel_txt)
    if not got_file.get("exists"):
        return _refusal(
            ADOPT_MANUSCRIPT_NOT_REAL,
            (f"受控拒（{ADOPT_MANUSCRIPT_NOT_REAL}）：`{rel_txt}` 不在盘上 ⇒ 没有可认领的"
             "真实稿件。下一步：先用 `manuscripts.list` / `fs.list` 看现有的稿；"
             "若这一份还没落，让它的产出方按自己的写口落稿后再接手"), rel=rel_txt)
    if not got_file.get("readable"):
        return _refusal(
            ADOPT_MANUSCRIPT_NOT_REAL,
            (f"受控拒（{ADOPT_MANUSCRIPT_NOT_REAL}）：`{rel_txt}` 的正文读不出来"
             f"（{got_file.get('why') or '不是可读的 UTF-8 文本'}）⇒ 不能认领一份读不出的稿。"
             "下一步：先 `fs.read` 那一份看是不是编码/权限坏了；修好或由产出方重落一份"
             "再接手"), rel=rel_txt)
    gate, problem = _acquire_gate(root)
    if gate is None:
        return _refusal("claim_unchecked", f"受控拒（claim_unchecked）：{problem}",
                        rel=rel_txt)
    try:
        claims, ok = mid._read_claims(root)
        if not ok:
            return _refusal(
                "claim_unchecked",
                (f"受控拒（claim_unchecked）：`{mid.CLAIMS_REL}` 读不出来 ⇒ "
                 "判不了这一份现在归谁。下一步：先修好占用登记（或跑 "
                 "`repair --selfheal` 看读数），再接手"), rel=rel_txt)
        holder = dict(claims.get(rel_txt) or {})
        state = _holder_state(store, holder)
        # 退场转交：台账行在收行之前还是 running，调用方点名的那一趟就是来源，不是活主。
        if state.get("live") and (
                (str(leaving_task or "").strip()
                 and str(state.get("task_id") or "") == str(leaving_task).strip())
                or (str(leaving_code or "").strip()
                    and str(state.get("code") or "") == str(leaving_code).strip())):
            state = {**state, "live": False, "state": "terminal",
                     "why": "这一趟正在收工（退场转交）"}
        # 2026-12-21：同一名册实例（同 instance_code）再被召唤时，挡住它认领自己的
        # 旧占用的「活主」其实是它自己正在跑的这一趟（O9 B2 t-000352 连拒 5 次）；
        # 同一实例接回自己的占用不是抢。别的实例仍在飞时照旧拒。
        if (state.get("live") and str(code or "").strip()
                and str(state.get("code") or "") == str(code).strip()):
            state = {**state, "live": False, "state": "terminal",
                     "why": f"同一实例 {code} 接回自己的占用（不是抢别人的活主）"}
        if not state.get("checked"):
            return _refusal(
                "claim_unchecked",
                (f"受控拒（claim_unchecked）：{state.get('why') or '活主没查成'} ⇒ "
                 "判不了这一份现在归谁，不写。下一步：先修好 `tasks` / 占用登记，"
                 "或跑 `repair --selfheal` 看读数"), rel=rel_txt)
        if state.get("live"):
            return _refusal(
                ADOPT_HELD_BY_LIVE_OWNER,
                (f"受控拒（{ADOPT_HELD_BY_LIVE_OWNER}）：`{rel_txt}` 现在归 "
                 f"{state.get('owner') or '未记'}（实例出生号 {state.get('code') or '未记'}，"
                 f"名册名 {state.get('roster_name') or '未记'}，状态 "
                 f"{state.get('status') or '未记'} / {_state_word(state.get('status'))}）"
                 "⇒ 它还有活主，不能抢。下一步：让它自己交出来（或等它收工，收工会把这一格"
                 "转交给同族活实例）；若它已经收工而这里仍显示在飞，跑 "
                 "`repair --selfheal` 看 S2 的转交 / adoptable 读数"),
                rel=rel_txt, holder=dict(holder), holder_state=dict(state))
        if str(state.get("state") or "") not in (
                "unattributed", "released", "orphaned", "terminal", "holder_absent"):
            return _refusal(
                "claim_unchecked",
                (f"受控拒（claim_unchecked）：`{rel_txt}` 的持有状态读成 "
                 f"{state.get('state') or '?'}，不在可接手的五档里 ⇒ 判不了。"
                 "下一步：跑 `repair --selfheal` 看 S2 的 adoptable 读数，再按那一格走"),
                rel=rel_txt, holder_state=dict(state))
        now = mid._now_iso()
        disp = dict(identity or {})
        roster = str(disp.get("instance") or instance or "").strip()
        prev = _who(holder)
        new_who = {"owner": owner_txt, "role": role_txt, "instance_code": code,
                   "task_id": task_txt, "at": now}
        chain = list(holder.get("chain") or []) if isinstance(holder.get("chain"), list) else []
        chain.append({"kind": "adopt", "from": prev, "to": new_who, "at": now,
                      "why": why_txt or "接手一份没有活主的稿"})
        fresh: dict[str, Any] = {
            "owner": owner_txt, "role": role_txt,
            "task_id": task_txt or str(holder.get("task_id") or ""),
            "instance_code": code, "instance": code,
            "roster_name": roster or str(holder.get("roster_name") or ""),
            "attributed": bool(disp.get("attributed", bool(code))),
            "identity_conflict": str(disp.get("conflict") or ""),
            "purpose": "", "sha256": str(got_file.get("sha256") or ""),
            "family": family, "target": "",
            "adopted_from": prev if holder else {},
            "adopt_state": str(state.get("state") or ""),
            "chain": chain, "why": why_txt, "evidence": str(evidence or ""),
            "at": now, "previous": holder,
        }
        claims[rel_txt] = fresh
        try:
            mid._write_claims(root, claims)
        except mid.ManuscriptIdError as exc:
            return _refusal("claim_unchecked",
                            f"受控拒（claim_unchecked）：{exc} ⇒ 这一格没写成",
                            rel=rel_txt)
        audit_row = {"at": now, "rel": rel_txt, "family": family,
                     "manuscript_id": manuscript_id, "owner": owner_txt,
                     "role": role_txt, "task_id": task_txt, "instance_code": code,
                     "why": why_txt, "evidence": str(evidence or ""),
                     "sha256": str(got_file.get("sha256") or ""),
                     "proof_sha256": str(got_file.get("proof_sha256") or ""),
                     "adopted_from": prev, "adopt_state": str(state.get("state") or ""),
                     "chain": chain}
        audit_problem = _append_audit(root, audit_row)
        return {"checked": True, "ok": True, "state": "adopted", "rel": rel_txt,
                "family": family, "manuscript_id": manuscript_id,
                "sha256": str(got_file.get("sha256") or ""),
                "holder": dict(fresh), "adopted_from": prev, "chain": chain,
                "audit": ADOPTIONS_REL, "audit_problem": audit_problem,
                "refused": "", "why": ""}
    finally:
        _release_gate(gate)
