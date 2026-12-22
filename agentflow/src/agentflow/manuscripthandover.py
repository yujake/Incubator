# -*- coding: utf-8 -*-
"""写权责任链的收工转交 / 无主登记一半（2026-12-13，从 `manuscriptresponsibility` 拆出）。

业主口径（逐字）：「真机上出现的那些问题是坏的，如果角色各自负责，不会出现无主的稿」。
收工不把稿放成无主：先转交给同族活实例；确实没有同族活实例才标 `orphaned` 并开一条
义务。跨族转交一律不许（接盘者的角色必须等于这一族的产出角色）。

拆出只为把两个文件都留在 `check_three_cells` 的 800 行软基线内；共享的活主判据 /
写锁 / holder 读数仍在 `manuscriptresponsibility`，本模块不造第二份。
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence

from .manuscriptresponsibility import (
    HANDOVER_WAKE_PREFIX, ORPHAN_OBLIGATION_PREFIX,
    _append_event_audit, _holder_state, _ids, _producer_role, _same_code,
    _state_word, _who, adopt_claim, adoptable_readings,
)

#: 收工转交找不到同族活实例的受控码（`errorstats.CODE_TABLE` 的出处指本文件的
#: `hand_over_claims_for`；码字面量必须在这里，判据走 AST 核）。
HANDOVER_NO_SAME_FAMILY_PEER = "handover_no_same_family_peer"


def _task_rows(store: Any) -> tuple[list[dict[str, Any]], str]:
    """`tasks` 全量行 + 问题串（读不出来是"没查成"）。"""
    if store is None:
        return [], "没有 store ⇒ 读不到台账"
    try:
        return [dict(r) for r in store.rows("tasks")], ""
    except Exception as exc:  # noqa: BLE001 —— 读不出来是"没查成"
        return [], f"`tasks` 读不出来（{type(exc).__name__}: {exc}）"


def _other_live_same_instance(store: Any, *, code: str, mine_task: str) -> bool:
    """同一实例是否还有别的在飞任务（有 ⇒ 占用仍归该实例，不该按"收工"转走）。

    2026-12-21 O9 现场：B2 一个实例有 119 条任务；任一 B2 任务结束都把整实例的
    claims 按"收工"去转交/标无主，而别的 B2 任务还在飞（adopt 必拒
    `adopt_held_by_live_owner`），同一批稿被反复开 orphan 任务。
    """
    if not code or store is None:
        return False
    try:
        rows = [dict(r) for r in store.rows("tasks")]
    except Exception:  # noqa: BLE001 —— 读不出来不猜"没有别的任务"；按原路走
        return False
    from .conductor import UNFINISHED_STATUSES
    from . import identity as _ID

    for row in rows:
        if str(row.get("kind") or ""):
            continue
        if str(row.get("status") or "") not in UNFINISHED_STATUSES:
            continue
        if str(row.get("task_id") or "") == str(mine_task or ""):
            continue
        try:
            got = _ID.absolute_identity(
                store, str(row.get("role") or ""),
                task_id=str(row.get("task_id") or ""),
                instance=str(row.get("instance") or "") or None)
        except Exception:  # noqa: BLE001 —— 判不了的行不算"在飞"
            continue
        if str(got.get("instance_code") or "") == str(code):
            return True
    return False


def _same_family_peer(store: Any, *, family: str, exclude_code: str,
                      exclude_task: str) -> dict[str, Any]:
    """找这一族的活接盘者（同族活实例 → 同族活父实例；多个按实例码定序选一个）。

    跨族一律不返回：接盘者的角色必须逐字等于这一族的产出角色。2026-12-21：
    多个同族活实例不再判"无法唯一确定"（那会把 B2 的全部稿反复标无主）；
    按实例码定序取第一个，并把候选全列在 `candidates` 里。`found=False` 只表示
    真没有同族活实例（或活实例全是跨族）。
    """
    role = _producer_role(family)
    out: dict[str, Any] = {"found": False, "code": "", "task_id": "", "role": role,
                           "instance": "", "actor": "", "kind": "", "candidates": [],
                           "why": ""}
    rows, problem = _task_rows(store)
    if problem:
        out["why"] = problem
        return out
    if not role:
        out["why"] = f"族 {family} 没有登记产出角色 ⇒ 判不了谁该接"
        return out
    from .conductor import UNFINISHED_STATUSES

    def _ident(row: Mapping[str, Any]) -> dict[str, Any]:
        try:
            from . import identity as _ID

            return _ID.absolute_identity(
                store, str(row.get("role") or ""),
                task_id=str(row.get("task_id") or ""),
                instance=str(row.get("instance") or "") or None)
        except Exception:  # noqa: BLE001 —— 这一行判不了就不算候选
            return {}

    live = [r for r in rows
            if not str(r.get("kind") or "")
            and str(r.get("status") or "") in UNFINISHED_STATUSES
            and str(r.get("role") or "") == role]
    hits: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = {}
    for row in live:
        tid = str(row.get("task_id") or "")
        if tid == str(exclude_task or ""):
            continue
        ident = _ident(row)
        code = str(ident.get("instance_code") or "")
        if not code or code == str(exclude_code or ""):
            continue
        hits.setdefault(code, []).append((row, ident))
    if len(hits) == 1:
        code, pairs = next(iter(hits.items()))
        row, ident = sorted(pairs, key=lambda x: str(x[0].get("started_at") or ""))[-1]
        display = dict(ident.get("display") or {})
        out.update(found=True, code=code, task_id=str(row.get("task_id") or ""),
                   instance=str(display.get("instance") or ""),
                   actor=str(display.get("actor") or ""), kind="same_family",
                   why=f"同族（{role}）的活实例 {code}（{row.get('task_id')}）")
        return out
    if len(hits) > 1:
        code = sorted(hits)[0]
        pairs = hits[code]
        row, ident = sorted(pairs, key=lambda x: str(x[0].get("started_at") or ""))[-1]
        display = dict(ident.get("display") or {})
        out.update(found=True, code=code, task_id=str(row.get("task_id") or ""),
                   instance=str(display.get("instance") or ""),
                   actor=str(display.get("actor") or ""), kind="same_family",
                   candidates=sorted(hits),
                   why=(f"同族（{role}）的活实例有 {len(hits)} 个"
                        f"（{'、'.join(sorted(hits))}）⇒ 按实例码定序选 {code}"
                        f"（{row.get('task_id')}）接盘"))
        return out
    by_task = {str(r.get("task_id") or ""): r for r in rows}
    leaving = by_task.get(str(exclude_task or "")) or {}
    parent = str(leaving.get("parent_task_id") or "")
    prow = by_task.get(parent) or {}
    if (parent and parent != str(exclude_task or "")
            and not str(prow.get("kind") or "")
            and str(prow.get("status") or "") in UNFINISHED_STATUSES
            and str(prow.get("role") or "") == role):
        ident = _ident(prow)
        pcode = str(ident.get("instance_code") or "")
        if pcode and pcode != str(exclude_code or ""):
            display = dict(ident.get("display") or {})
            out.update(found=True, code=pcode, task_id=parent,
                       instance=str(display.get("instance") or ""),
                       actor=str(display.get("actor") or ""),
                       kind="same_family_parent",
                       why=f"同族（{role}）的活父实例 {pcode}（{parent}）")
            return out
    if not out["why"]:
        out["why"] = (f"没有同族（{role}）的活实例，也没有同族的活父实例"
                      "⇒ 这一条不能转交")
    return out


def _existing_board_item(conductor: Any, key: str) -> str:
    """同 `input_key` 的未收口板项（幂等：同一件事不重复开）。"""
    scan = getattr(conductor, "_tasks", None)
    if not callable(scan):
        return ""
    try:
        rows = scan()
    except Exception:  # noqa: BLE001 —— 读不到就照常开一条
        return ""
    for row in rows:
        if (str(row.get("input_key") or "") == key
                and str(row.get("item_state") or "") != "done"):
            return str(row.get("task_id") or "")
    return ""


def _child_depth(conductor: Any, parent_task_id: Any, *, fallback: Any = 1) -> int:
    """通知类板项的深度 = 父任务 depth + 1（2026-12-22 O10 task_depth 根因）。"""
    pid = str(parent_task_id or "").strip()
    base = max(1, int(fallback or 1))
    if not pid or conductor is None:
        return base
    try:
        rows = conductor._tasks()
    except Exception:  # noqa: BLE001
        return base
    for row in rows or ():
        if str((row or {}).get("task_id") or "") == pid:
            try:
                return max(1, int((row or {}).get("depth") or 1)) + 1
            except (TypeError, ValueError):
                return base
    return base


def _wake_handover(conductor: Any, *, target: Mapping[str, Any], rel: str,
                   prev: Mapping[str, Any], reason: str) -> dict[str, Any]:
    """叫醒接盘者：同一条板项投递路（`Conductor.open_item`）。"""
    out = {"checked": False, "item_id": "", "why": ""}
    if conductor is None:
        out["why"] = "这一趟没有 conductor ⇒ 叫醒项开不了（转交已落盘，读数无主）"
        return out
    tid = str(target.get("task_id") or "")
    key = f"{HANDOVER_WAKE_PREFIX}{rel}@{tid}"
    existing = _existing_board_item(conductor, key)
    if existing:
        out.update(checked=True, item_id=existing, why="同键的叫醒项已存在（不重开）")
        return out
    try:
        out["item_id"] = str(conductor.open_item(
            kind="message", role=str(target.get("role") or ""), expects="ack",
            action="message", summary=f"收工转交稿：{rel}",
            called_by="handover", parent_task_id=tid,
            depth=_child_depth(conductor, tid, fallback=1),
            input_key=key) or "")
        body = (f"`{rel}` 原来归 {prev.get('owner') or '未记'}（实例出生号 "
                f"{prev.get('instance_code') or '未记'}，台账号 {prev.get('task_id') or '未记'}）。"
                f"它已收工，这一格转交给你（{target.get('code') or '未记'}）。"
                f"收工理由：{reason or '未记'}。\n"
                "你接手之后若还要改这份稿，用你自己的写口续写；要换人接手，"
                "再走一次收工转交或让它用 `manuscripts.adopt_claim` 接手。")
        conductor.set_item_detail(out["item_id"], body)
        out.update(checked=True, why="叫醒项已开")
    except Exception as exc:  # noqa: BLE001 —— 转交已落盘，消息没开成要如实报
        out["why"] = f"叫醒项没开成（{type(exc).__name__}: {exc}）"
    return out


def _unique_live_top(store: Any) -> dict[str, Any]:
    """工作区里唯一的活 M 顶趟（与 `selfheal._unique_top` 同口径，只读）。"""
    rows, problem = _task_rows(store)
    if problem:
        return {}
    from . import schema as _S
    from .conductor import UNFINISHED_STATUSES

    hits = [r for r in rows
            if str(r.get("role") or "") == _S.CONDUCTOR_ROLE
            and not str(r.get("parent_task_id") or "")
            and str(r.get("action") or "") == "run"
            and str(r.get("called_by") or "") == "user"
            and not str(r.get("kind") or "")
            and str(r.get("status") or "") in UNFINISHED_STATUSES]
    hits.sort(key=lambda r: str(r.get("started_at") or ""))
    return dict(hits[0]) if hits else {}


def _open_orphan_obligation(conductor: Any, *, store: Any, rel: str, family: str,
                            prev: Mapping[str, Any], reason: str) -> dict[str, Any]:
    """无主稿开一条义务：给能接的人（同族角色；M 顶趟点名收件人）。"""
    out = {"checked": False, "item_id": "", "why": "", "code": HANDOVER_NO_SAME_FAMILY_PEER}
    # 2026-12-22 业主口径：orphan 不作为需清义务（稿可能被换下/放弃，无需再进台账）。
    out.update(checked=True, why="orphan 不作为需清义务：稿可能被换下/放弃，无需再进台账")
    return out
    if conductor is None:
        out["why"] = "这一趟没有 conductor ⇒ 无主义务开不了（orphaned 已落盘）"
        return out
    key = f"{ORPHAN_OBLIGATION_PREFIX}{rel}"
    existing = _existing_board_item(conductor, key)
    if existing:
        out.update(checked=True, item_id=existing, why="同键的无主义务已存在（不重开）")
        return out
    role = _producer_role(family) or "M"
    # 2026-12-20（O7 t-000189）：无主稿通知按角色地址找同族实例，不再挂在顶趟 M 名下。
    # 顶趟项在 _item_authority 里只许人处置（M 撤不了自己名下的项），通知会永远 pending；
    # 挂空父：同族活实例读得到，M 也能按三档证据 void。它是"等同族接手"的待派通知。
    parent = None
    try:
        out["item_id"] = str(conductor.open_item(
            kind="notice", role=role, expects="work", action="notice",
            summary=f"无主稿待接手：{rel}", called_by="handover",
            parent_task_id=parent, depth=1, input_key=key) or "")
        body = (f"`{rel}`（族 {family}）现在没有活主：原持有 "
                f"{prev.get('owner') or '未记'}（实例出生号 {prev.get('instance_code') or '未记'}，"
                f"台账号 {prev.get('task_id') or '未记'}）已收工，而"
                f"{reason or '没有找到同族活实例'}。\n"
                f"下一步：由同族（{role}）的活实例用 `manuscripts.adopt_claim` 接手这一份；"
                f"找不到就让 M 派一个 {role} 实例来。不许跨族塞给别的角色。")
        conductor.set_item_detail(out["item_id"], body)
        out.update(checked=True, why="无主义务项已开")
    except Exception as exc:  # noqa: BLE001 —— orphaned 已落盘，义务没开成要如实报
        out["why"] = f"无主义务项没开成（{type(exc).__name__}: {exc}）"
    return out


def sweep_terminal_claims(workspace: Any, *, store: Any = None,
                          conductor: Any = None, apply: bool = True) -> dict[str, Any]:
    """S2 的判定与读数（selfheal 只留一行调用，体量留在 800 行以内）。

    逐条：终态 / 已释放 / 无主 / 无身份持有者 ⇒ 调 `handover_claim`（它内部走
    `adopt_claim`）；有同族活实例 ⇒ 转交（`healed`），没有 ⇒ `orphaned` + 开义务
    （claims 一个字节不写）。另返回 `adoptable`（只读，逐条 rel + 家族 + 正文 sha）。
    """
    mid = _ids()
    out: dict[str, Any] = {"checked": True, "rows": [], "handed_over": [],
                           "orphaned": [], "readback": [], "write_count": 0,
                           "why": "", "adoptable": [], "adoptable_checked": True}
    try:
        rows = [dict(r) for r in store.rows("tasks")]
    except Exception as exc:  # noqa: BLE001 —— 读不出来是"没查成"
        out.update(checked=False, why=f"`tasks` 读不出来（{type(exc).__name__}: {exc}）")
        return out
    from .conductor import TERMINAL_STATUSES

    by_id = {str(r.get("task_id") or ""): r for r in rows}

    def _terminal(row: Mapping[str, Any]) -> bool:
        return str((row or {}).get("status") or "") in TERMINAL_STATUSES

    claims, ok = mid._read_claims(workspace)
    if not ok:
        out.update(checked=False,
                   why=f"`{mid.CLAIMS_REL}` 读不出来 ⇒ S2 没查成（不是「没有占用」）")
        return out
    plans: list[dict[str, Any]] = []
    for rel, holder in sorted(claims.items()):
        if not isinstance(holder, Mapping):
            continue
        if str(holder.get("released_at") or "").strip():
            out["rows"].append({"status": "nothing", "rel": rel,
                                "why": "已释放（墓碑不占写权）"})
            continue
        if str(holder.get("purpose") or "").strip():
            continue                       # 收编登记是事件，不是写权占用
        held_task = str(holder.get("task_id") or "")
        held_code = str(holder.get("instance_code") or "")
        row = by_id.get(held_task) if held_task else None
        if row is None and held_code:
            row = by_id.get(held_code) or next(
                (r for r in rows if str(r.get("instance") or "") == held_code), None)
        if row is not None and not _terminal(row):
            out["rows"].append({"status": "nothing", "rel": rel,
                                "why": f"持有者 {row.get('task_id')} 还在飞"})
            continue
        plans.append({"rel": rel, "holder": dict(holder)})
    for one in plans:
        rel = one["rel"]
        got = handover_claim(
            workspace, rel, from_owner=dict(one.get("holder") or {}),
            why="selfheal:terminal-holder",
            evidence=f"selfheal S2；原持有 {str((one.get('holder') or {}).get('instance_code') or '未记')}",
            store=store, conductor=conductor, apply=apply, open_obligation=True)
        state = str(got.get("state") or "")
        if state == "handed_over":
            row = {"status": "healed", "rel": rel, "target": str(got.get("to") or ""),
                   "family": str(got.get("family") or ""),
                   "why": str(got.get("why") or "")}
            out["rows"].append(row)
            out["handed_over"].append(rel)
            continue
        if state == "orphaned":
            obligation = dict(got.get("obligation") or {})
            out["rows"].append({"status": "orphaned", "rel": rel,
                                "code": str(got.get("code") or ""),
                                "family": str(got.get("family") or ""),
                                "obligation": str(obligation.get("item_id") or ""),
                                "why": str(got.get("why") or "")
                                       + "（claims 未改：等活实例 adopt）"})
            out["orphaned"].append(rel)
            continue
        why = str(got.get("why") or "转交没有命中（不折成「没有占用」）")
        out["rows"].append({"status": "nothing" if "活主" in why else "unrepairable",
                            "rel": rel, "family": str(got.get("family") or ""),
                            "why": why})
    if out["handed_over"]:
        claims_now, ok_now = mid._read_claims(workspace)
        if not ok_now:
            out["readback"].append("S2 写后回读没查成：占用登记读不出来")
            out["checked"] = False
        else:
            for rel in out["handed_over"]:
                holder = dict(claims_now.get(rel) or {})
                if str(holder.get("released_at") or "").strip():
                    out["readback"].append(f"S2 {rel} 回读是 released（转交不许落成释放）")
                if not str(holder.get("instance_code") or "").strip():
                    out["readback"].append(f"S2 {rel} 回读没有新主人的实例码")
            if out["readback"]:
                out["checked"] = False
    try:
        adopt = adoptable_readings(workspace, store=store)
        out["adoptable"] = list(adopt.get("rows") or [])
        out["adoptable_checked"] = bool(adopt.get("checked"))
    except Exception as exc:  # noqa: BLE001 —— 读数失败不改变已落盘的转交
        out["adoptable_checked"] = False
        out["why"] = f"adoptable 读数没取到（{type(exc).__name__}: {exc}）"
    # 无主那条一个字节都不写 claims（等活实例 adopt），所以 write_count 只数真转交的。
    out["write_count"] = len(out["handed_over"])
    out["why"] = (f"转交 {len(out['handed_over'])} 条、无主 "
                  f"{len(out['orphaned'])} 条")
    return out


def _owner_label(from_owner: Any) -> str:
    """转交来源的人话（dict / 字符串都认；空串 = 未记）。"""
    if isinstance(from_owner, Mapping):
        who = _who(from_owner)
        return (f"{who.get('owner') or '未记'}（实例出生号 "
                f"{who.get('instance_code') or '未记'}，台账号 "
                f"{who.get('task_id') or '未记'}）")
    return str(from_owner or "").strip() or "未记"


def handover_claim(root: Any, rel: Any, *, from_owner: Any = "", why: str = "",
                   evidence: Any = "", store: Any = None, conductor: Any = None,
                   apply: bool = True, open_obligation: bool = False,
                   leaving_code: Any = "", leaving_task: Any = "") -> dict[str, Any]:
    """收工转交的唯一入口：找到同族活实例就内部调 `adopt_claim`；找不到返回 orphaned。

    这是"认领 / 接手只有一个写口"那句话的落点：本函数不自己写 claims，转交那一路
    走 `adopt_claim`（所以条目与直接认领逐字段一致：`adopted_from` / `chain` /
    `adopt_state` 都在）。找不到同族活实例 ⇒ 返回 `state="orphaned"` + 理由，
    一个字节都不写（需要义务项时由调用方传 `open_obligation=True`）。

    返回 `{state, to, family, why, reading, wake, obligation, code, from}`，
    `state ∈ handed_over | orphaned | nothing`。
    """
    mid = _ids()
    rel_txt = str(rel or "").strip().replace("\\", "/")
    out: dict[str, Any] = {"state": "nothing", "to": "", "family": "", "why": "",
                           "reading": {}, "wake": {}, "obligation": {}, "code": "",
                           "from": {}}
    claims, ok = mid._read_claims(root)
    if not ok:
        out["why"] = (f"`{mid.CLAIMS_REL}` 读不出来 ⇒ 转交没查成"
                      "（不是「没有活主」）")
        out["reading"] = {"checked": False, "why": out["why"]}
        return out
    holder = dict(claims.get(rel_txt) or {})
    family = mid.family_of_rel(rel_txt)
    out["family"] = family
    out["from"] = _who(holder)
    if not family:
        out["why"] = f"`{rel_txt}` 认不出手稿族 ⇒ 不能转交（不猜一个族）"
        return out
    state = _holder_state(store, holder)
    if not state.get("checked"):
        out["why"] = f"活主没查成（{state.get('why') or '没有原因'}）⇒ 不转交"
        out["reading"] = {"checked": False, "holder_state": dict(state)}
        return out
    if state.get("live"):
        # 退场那一刻台账行往往还是 running（`_settle_items_at_exit` 跑在收行之前）。
        # 调用方显式点名"这一趟正在走"时，它就是转交的来源，不算活主挡路。
        mine_task = str(leaving_task or "").strip()
        mine_code = str(leaving_code or "").strip()
        if not ((mine_task and str(state.get("task_id") or "") == mine_task)
                or (mine_code and str(state.get("code") or "") == mine_code)):
            out.update(state="nothing",
                       why=(f"`{rel_txt}` 还有活主（{state.get('owner') or '未记'}，"
                            f"实例出生号 {state.get('code') or '未记'}，状态 "
                            f"{state.get('status') or '未记'} / "
                            f"{_state_word(state.get('status'))}）⇒ 不转交"),
                       reading={"checked": True, "holder_state": dict(state)})
            return out
        state = {**state, "live": False, "state": "terminal",
                 "why": "这一趟正在收工（退场转交）"}
    target = _same_family_peer(store, family=family,
                               exclude_code=str(state.get("code") or ""),
                               exclude_task=str(state.get("task_id") or ""))
    if not target.get("found"):
        message = (
            f"受控拒（{HANDOVER_NO_SAME_FAMILY_PEER}）：没有同族的活实例可以接手 "
            f"`{rel_txt}`（族 {family}，期望接盘角色 {_producer_role(family) or '?'}；"
            f"原持有 {_owner_label(holder)}）—— {target.get('why') or '没有候选'}。"
            "已记 orphaned（不写 claims），需要时由调用方开一条义务给能接的人。"
            "下一步：由 M 派一个同族活实例来，让它用 `manuscripts.adopt_claim` "
            "接手；或让同族的父支来接。不许跨族塞给别的角色。")
        out.update(state="orphaned", why=message, code=HANDOVER_NO_SAME_FAMILY_PEER)
        if apply and open_obligation:
            out["obligation"] = _open_orphan_obligation(
                conductor, store=store, rel=rel_txt, family=family,
                prev=_who(holder), reason=why or message)
        return out
    out["to"] = str(target.get("code") or "")
    if not apply:
        out.update(state="handed_over",
                   why=f"计划转交给同族活实例 {target.get('code')}（{target.get('why')}）")
        return out
    evidence_txt = "；".join(
        x for x in (str(evidence or "").strip(),
                    f"由 selfheal 转交：from_owner={_owner_label(from_owner)}")
        if x)
    got = adopt_claim(
        root, rel_txt,
        owner=str(target.get("actor") or target.get("code") or ""),
        task_id=str(target.get("task_id") or ""),
        role=str(target.get("role") or ""),
        why=str(why or "收工转交同族活实例"), evidence=evidence_txt,
        instance_code=str(target.get("code") or ""),
        instance=str(target.get("instance") or ""), store=store,
        identity={"actor": target.get("actor") or target.get("code") or "",
                  "instance": str(target.get("instance") or ""),
                  "instance_code": str(target.get("code") or ""),
                  "attributed": True},
        leaving_code=leaving_code, leaving_task=leaving_task)
    out["reading"] = dict(got)
    if got.get("ok"):
        out.update(state="handed_over",
                   why=(f"已转交给同族活实例 {target.get('code')}"
                        f"（{target.get('why')}）；条目由 adopt_claim 写"))
        out["wake"] = _wake_handover(
            conductor, target=target, rel=rel_txt, prev=_who(holder),
            reason=str(why or "收工转交同族活实例"))
        return out
    out.update(state="nothing", code=str(got.get("refused") or ""),
               why=str(got.get("why") or "转交没成（adopt_claim 拒绝）"))
    return out


def hand_over_claims_for(root: Any, *, instance_code: Any = "", task_id: Any = "",
                         role: Any = "", store: Any = None, conductor: Any = None,
                         reason: str = "", by: str = "",
                         only_rels: Sequence[str] | None = None,
                         apply: bool = True) -> dict[str, Any]:
    """一个实例收工时批量转交：逐条调 `handover_claim`，不自己写 claims。

    转交成功的那一条由 `adopt_claim` 写（条目与直接认领逐字段一致）；找不到同族活
    实例的那一条只记 `orphaned` 并开义务，claims 一个字节不动（原 holder 仍在，
    `claim_for_write` 对别的写者仍读 other，`adopt_claim` 可接手）。
    """
    out: dict[str, Any] = {"checked": True, "handed_over": [], "orphaned": [],
                           "settled": [], "retire": {}, "rows": [], "count": 0,
                           "wake_items": [],
                           "obligation_items": [], "problems": [],
                           "audit_problem": "", "why": ""}
    mid = _ids()
    code = str(instance_code or "").strip()
    mine_task = str(task_id or "").strip()
    only = {str(x).replace("\\", "/") for x in (only_rels or []) if str(x).strip()}
    if not code and not only:
        out.update(checked=False,
                   why="没有实例级绝对编码 / 没有点名稿件 ⇒ 不知道转交谁的占用")
        return out
    if code and not only and _other_live_same_instance(store, code=code, mine_task=mine_task):
        out.update(why=(f"实例 {code} 还有别的在飞任务 ⇒ 占用仍归该实例；"
                        "本次不收尾它的 claims（不转交、不标无主）"))
        return out
    claims, ok = mid._read_claims(root)
    if not ok:
        out.update(checked=False,
                   why=(f"`{mid.CLAIMS_REL}` 读不出来 ⇒ 转交没查成"
                        "（不是「没有占用」）"))
        return out
    audit: list[dict[str, Any]] = []
    # 2026-12-21 根因：写权占用没有"已结算"终态 —— 稿已经进入已签命题 / 已放弃
    # 命题 / 活跃实验后，占用仍挂在该实例名下；每次同实例再收工都重开 orphan
    # 通知。先按 staleboard 的同一套证据口径结算这些占用（写 released 墓碑），
    # 它们不再进入转交/无主。
    retire_rels: dict[str, str] = {}
    if store is not None:
        from . import staleboard as _SB

        for rel, holder in sorted(claims.items()):
            if not isinstance(holder, Mapping):
                continue
            if str(holder.get("purpose") or "") or str(holder.get("released_at") or "").strip():
                continue
            if only and rel not in only:
                continue
            held_code = str(holder.get("instance_code") or "").strip()
            held_task = str(holder.get("task_id") or "").strip()
            if code:
                if held_code:
                    if not _same_code(held_code, code):
                        continue
                elif held_task and mine_task and held_task != mine_task:
                    continue
                elif not held_task:
                    continue
            got = _SB.orphan_claim_closure(store, rel)
            if got.get("settled"):
                retire_rels[rel] = str(got.get("why") or "稿已结算")
    if retire_rels:
        from .manuscriptclaims import release_claims_for

        retired = release_claims_for(
            root, instance_code=code, task_id=mine_task, role=role,
            reason="settled: 稿已进入已签命题 / 已放弃命题 / 活跃实验证据面，写权占用退休",
            by=str(by or "handover"), store=store, only_rels=list(retire_rels))
        out["retire"] = retired
        done = set(retired.get("released") or [])
        for rel in retire_rels:
            if rel in done:
                out["settled"].append(rel)
                out["rows"].append({"rel": rel, "kind": "settled",
                                    "why": retire_rels[rel]})
    for rel, holder in sorted(claims.items()):
        if not isinstance(holder, Mapping):
            continue
        if str(holder.get("purpose") or ""):
            continue
        if only and rel not in only:
            continue
        if rel in out["settled"]:
            continue
        if str(holder.get("released_at") or "").strip():
            continue
        held_code = str(holder.get("instance_code") or "").strip()
        held_task = str(holder.get("task_id") or "").strip()
        if not only and code:
            if held_code:
                if not _same_code(held_code, code):
                    continue
            elif held_task and mine_task and held_task != mine_task:
                continue
            elif not held_task:
                continue
        got = handover_claim(
            root, rel, from_owner=_who(holder), why=reason,
            evidence=(f"by={by}" if by else "") + (f"；task={mine_task}" if mine_task else ""),
            store=store, conductor=conductor, apply=apply, open_obligation=True,
            leaving_code=code, leaving_task=mine_task)
        now = mid._now_iso()
        if got.get("state") == "handed_over":
            out["handed_over"].append(rel)
            if got.get("wake"):
                out["wake_items"].append(got["wake"])
            audit.append({"at": now, "rel": rel, "kind": "handover",
                          "from": got.get("from") or {}, "to": got.get("to") or "",
                          "family": got.get("family") or "", "by": str(by or ""),
                          "why": str(reason or ""), "release_task_id": mine_task})
            out["rows"].append({"rel": rel, "kind": "handover",
                                "target": got.get("to") or "",
                                "target_task": ((got.get("reading") or {}).get("holder")
                                                or {}).get("task_id", ""),
                                "family": got.get("family") or "",
                                "code": "", "why": got.get("why") or ""})
            continue
        if got.get("state") == "orphaned":
            out["orphaned"].append(rel)
            if got.get("obligation"):
                out["obligation_items"].append(got["obligation"])
            audit.append({"at": now, "rel": rel, "kind": "orphaned",
                          "from": got.get("from") or {}, "to": "",
                          "family": got.get("family") or "", "by": str(by or ""),
                          "why": got.get("why") or "", "release_task_id": mine_task})
            out["rows"].append({"rel": rel, "kind": "orphaned",
                                "code": got.get("code") or HANDOVER_NO_SAME_FAMILY_PEER,
                                "family": got.get("family") or "",
                                "why": got.get("why") or ""})
            continue
        out["rows"].append({"rel": rel, "kind": "skipped",
                            "code": got.get("code") or "",
                            "family": got.get("family") or "",
                            "why": got.get("why") or ""})
    if apply:
        out["audit_problem"] = _append_event_audit(root, audit)
    out["count"] = len(out["handed_over"]) + len(out["orphaned"])
    out["write_count"] = len(out["handed_over"])
    out["why"] = ("没有要转交的写权占用" if not (out["count"] or out["settled"]) else
                  f"转交 {len(out['handed_over'])} 条、无主 {len(out['orphaned'])} 条"
                  + (f"、已结算退休 {len(out['settled'])} 条" if out["settled"] else "")
                  + (f"（实例 {code}）" if code else ""))
    return out
