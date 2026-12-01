# -*- coding: utf-8 -*-
"""收工前自动收尾的只读判据：哪些静默的节点会被销掉。

## 为什么单独一个模块（ROOTGATE-③，2026-11-19）

同一份判据有两个读者，而它们一个写盘、一个不许写盘：

- ``agent_loop._auto_retire_ready``：``final`` 闸真的调 ``Secretary.retire`` 把它们销掉；
- ``closing.machine_feeders``：收工门只读（``check_closing`` 不写任何东西），
  但它要回答"收尾前自动收尾会销哪些、销完之后这一支干不干净"。

改前只有第一个读者有这份判据：``closing`` 的 retire 格读的是销号前的快照，
所以最后一次 closing 必写"retire 不干净"，而 38 秒后 final 闸自己把它清干净
（真机 ``projects/lp-ball-11``：18:20:40–43 销了 20 个）—— 读数与事实错位。
把"静默"这一条判据放在这里，两处读同一份，错位就没有了。

## 判据一个字都不放宽（RETIREFIX，2026-11-21）

只认 ``retire_ready`` 的 ``branch == "waiting_no_children"``。有一档例外，它把
"无未消项"拆成两种情形（``items_open == 0`` 或"名下只剩 ``expects="ack"`` 的通知"）：

- 真机 ``projects/lp-ball-15``：``t-000047`` / ``t-000122`` 都是静默、无活跃子，
  名下各挂 1 / 2 条 ``expects="ack"`` 的到点通知（收件人就是它们自己），而优雅停止
  已经把那三条翻成 ``block``（``stopctl.block_remaining_tasks``）—— ``block -> done``
  是状态机倒退，收件人自己都 ack 不动，那几条永远不会被收口。改前这条链互锁：
  自动收尾不碰它（``items_open != 0``），于是 final 闸永远报"retire 不干净"。
- 出口不是"把 ack 替它做掉"（父代 ack 被 ``conductor.ack`` 的 ``not_yours`` 拒），
  而是 ``conductor.void_items`` 那条既有的作废口：先把节点销掉，再把它名下那几条
  「只剩 ack、且已被框架自己翻成 block」的通知按"收件人已销号 ⇒ 叫不醒"作废
  （``void_items(revoke=False)`` 的 deaf 判据本来就要求"已销号 / 兜底表被永久抑制"）。
  作废留六格痕，可复核。
- 不放宽的四格：``expects=work`` 的交付项（``b-register@`` / ``v-resubmit@``）一条都
  不作废；``queued`` / ``seen`` 的通知（收件人还来得及 ack）一条都不作废 —— 业主
  「就做手，不兜底」说的正是这一档；根（M）自己名下的项不碰（``_item_authority``
  也不许 M 改 M 的项）；逐条读数缺一项就整节点不碰（fail-closed）。"整棵树干净"的
  定义一个字没动（``retire_integrity.complete`` 仍要求 ``nodes`` 与 ``dirty`` 都空）。

``plan_retire`` 额外做一步只读的闭包：一个 ``waiting_with_children`` 的父，在它那些
活跃子都在候选里时，子销完之后它也会就绪（``_auto_retire_ready`` 是靠"销一轮、再读
一轮"发现这件事的；这里不写盘，只能用闭包把同一件事算出来，轮数上限与
``_auto_retire_ready`` 同为 ``MAX_ROUNDS``）。

## 「待机 + timer」必须与写口读同一份事实（2026-12-01，R1）

真机 ``projects/paper-rewrite-2`` 的形态：收工门（本模块的 ``project_retire``）说
"162 个都会销掉 ⇒ 干净"，而同一份 ``retire_integrity`` 里还有 6 个节点挂着 timer
在待机；final 闸真的去销时，``Secretary.retire`` 按 ``conductor.retire_state_of``
（时钟感知的三态）判它们"不是静默 ⇒ 不许销"，于是只销掉其余节点、final 连拒三次，
整趟 ``no_result``、用户零交付。

改前本模块只读 ``retire_ready``（它看的是台账 ``status``，不读时钟）⇒ 投影把
"待机 + 挂着 timer"当成"静默可销"。现在候选判据多读一格、而且读的是写口那一格
（``cond.retire_state_of``，``Secretary.retire`` 的静默闸同源）：不是静默 ⇒ 不进候选，
``kept`` 里逐条写 ``conductor.retire_refusal`` 的原话（"它还会醒过来"）。于是

- 收工门能提前看见"这一支收不干净"（不再等 final 才拒）；
- 两个读者（``closing`` 只读投影 / ``final`` 闸实物写口）对同一现场给同一结论。

``delivery_risk`` 是这一份事实的可读结论：``ok`` / ``would_refuse``（逐号点名）/
``unknown``，回答的正是"这一趟会不会零交付"。
"""
from __future__ import annotations

from typing import Any, Mapping

#: 与 ``_auto_retire_ready`` 的循环上限同一档（防病态树 / 防闭包不收敛）。
MAX_ROUNDS = 6

#: 自动收尾唯一允许作废的未消项类型（要交付的活 ``work`` 一条都不许）。
VOIDABLE_EXPECTS = "ack"

#: 自动收尾唯一允许作废的 ``item_state``：``block`` 是「框架自己」在优雅停止时翻的那一档
#: （唯一写入点是 ``stopctl.block_remaining_tasks``）。为什么只认这一档：``block`` 之后
#: 连收件人都 ack 不动（``block -> done`` 是状态机倒退，``conductor.ack`` 报 ``state_error``）
#: ⇒ 这几条已经没有人能收口，是框架自己把路堵死的，收尾时当然由框架自己收拾。
#: 反过来，``queued`` / ``seen`` 的通知是"收件人还来得及 ack"的那一档（d68 的
#: ``conductor.ack`` 就是那只手）—— 那一档框架一个字节都不许替它收（业主「就做手，不兜底」）。
VOIDABLE_STATES: tuple[str, ...] = ("block",)


def voidable_items(info: Mapping[str, Any]) -> list[str]:
    """这一节点"销号之后可以作废"的未消项编号（不满足 ⇒ 空表）。

    四条 fail-closed（缺一条就整节点不碰 —— 只作废已知的那几条会把未知的留在板上，
    "清干净"就成了假读数）：

    1. ``branch == "waiting_no_children"``：它自己静默、名下没有活跃子（还在飞的不碰）；
    2. ``items_open_ids`` 的条数与 ``items_open`` 对得上（读不出逐条 = 不碰）；
    3. 逐条 ``expects == "ack"``（有一条是 ``work`` 就整节点不碰）；
    4. 逐条 ``item_state`` 都在 ``VOIDABLE_STATES``（框架在优雅停止时翻的 ``block``）——
       ``queued`` / ``seen`` 那一档是收件人还来得及 ack 的，不许框架替它收。
    """
    if str(info.get("branch") or "") != "waiting_no_children":
        return []
    open_n = int(info.get("items_open") or 0)
    ids = [str(x) for x in (info.get("items_open_ids") or []) if str(x)]
    expects = dict(info.get("items_open_expects") or {})
    states = dict(info.get("items_open_states") or {})
    if open_n <= 0 or len(ids) != open_n:
        return []
    if any(str(expects.get(i) or "") != VOIDABLE_EXPECTS for i in ids):
        return []
    if any(str(states.get(i) or "") not in VOIDABLE_STATES for i in ids):
        return []
    return ids


def dirty_voidables(cell: Mapping[str, Any]) -> list[str]:
    """已经销号、可名下还有未消项的节点（``retire_integrity.dirty`` 那一档）里能只作废的那几条。

    为什么需要它（RETIREFIX 复算，真机 lp-ball-15）：一个名册名可以绑多个台账号
    （复用），按其中一个号销号就同时销掉全部绑过的号 —— 那几笔的 ack 通知不会经过
    "逐个节点"那一轮，于是它们是"已销号 + 名下还有 block 通知"（``dirty``）。这一档
    不需要再销号，只需要把作废口走一遍，否则 ``retire_integrity`` 永远算 dirty。

    判据与 :func:`voidable_items` 同源：``open_items`` 与 ``open_item_ids`` 对得上、
    逐条 ``expects == "ack"``、逐条 ``item_state`` 都在 ``VOIDABLE_STATES``。
    """
    open_n = int(cell.get("open_items") or 0)
    ids = [str(x) for x in (cell.get("open_item_ids") or []) if str(x)]
    expects = dict(cell.get("open_item_expects") or {})
    states = dict(cell.get("open_item_states") or {})
    if open_n <= 0 or len(ids) != open_n:
        return []
    if any(str(expects.get(i) or "") != VOIDABLE_EXPECTS for i in ids):
        return []
    if any(str(states.get(i) or "") not in VOIDABLE_STATES for i in ids):
        return []
    return ids


def _refusal_why(got: Mapping[str, Any], tid: str) -> str:
    """写口那一句拒信的原话（``conductor.retire_refusal`` 是唯一措辞来源）。

    为什么不在本模块另写一句：同一件事（"它现在是待机 / 在飞 / 读不到"）如果这里
    自己拼，两处措辞迟早漂；而漂的后果是收工门说"等它"，final 闸说"再等一会儿"，
    模型读到的是两份不一样的下一步。读不到措辞就退回一句只含读数的保底串
    （不折成"没有挡路的"）。
    """
    try:
        from .conductor import retire_refusal

        return str(retire_refusal(got, tid=str(tid)).get("why") or "")
    except Exception:  # noqa: BLE001 —— 措辞读不成不许把整格带走
        return (f"{tid} 现在不是静默（state={got.get('state') or 'unknown'}）"
                "⇒ 不许销（fail-closed）")


def _silence_of(cond: Any, tid: str,
                snapshot: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """这一节点销号门的静默读数（``conductor.retire_state_of``，时钟感知）。

    为什么必须读这一格：``retire_ready`` 只台账 ``status``，一个已落终态、但时钟上
    还挂着 timer 的节点在它眼里就是 ``waiting_no_children``（"可销"）；而真正的写口
    ``Secretary.retire`` 读的是 ``retire_state_of``（``agent_state``，时钟感知），
    它会以 ``target_not_silent`` 拒掉。两个读者读的不是同一份事实，收工门就会把
    "销不掉的节点"投影成"会销掉"（真机 paper-rewrite-2：162 vs 8/163）。

    ``snapshot`` 可复用一次 ``activity_snapshot``：整个子树的静默判定只读一次盘。
    返回 ``{"checked","silent","state","state_label","why","waiters","wait_any",
    "waiting_for"}``；``checked=False`` / ``silent=None`` 是"读不到"，不是"静默"
    （fail-closed：读不到就不许投影成可销）。
    """
    out: dict[str, Any] = {"checked": False, "silent": None, "state": "",
                           "state_label": "", "why": "", "waiters": [],
                           "wait_any": {}, "waiting_for": []}
    fn = getattr(cond, "retire_state_of", None)
    if not callable(fn):
        out["why"] = ("这个 conductor 没有 `retire_state_of`（销号门的静默判据没接上）"
                      "⇒ 读不到它是不是静默，不许把它投影成可销（fail-closed）")
        return out
    try:
        if snapshot is not None:
            got = fn(tid, snapshot=snapshot)
        else:
            got = fn(tid)
    except TypeError:
        # 旧签名（不接 `snapshot`）：退回逐节点读，判据不变。
        try:
            got = fn(tid)
        except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
            out["why"] = (f"静默读数没读成（{type(exc).__name__}: {exc}）"
                          "⇒ 不许销（fail-closed）")
            return out
    except Exception as exc:  # noqa: BLE001 —— 读不成是"没查成"
        out["why"] = (f"静默读数没读成（{type(exc).__name__}: {exc}）"
                      "⇒ 不许销（fail-closed）")
        return out
    if not isinstance(got, Mapping):
        out["why"] = ("销号门的静默读数不是对象（这一格的契约变了）"
                      "⇒ 读不到它是不是静默，不许销（fail-closed）")
        return out
    checked = bool(got.get("checked"))
    out.update(checked=checked,
               silent=(bool(got.get("silent")) if checked else None),
               state=str(got.get("state") or ""),
               state_label=str(got.get("state_label") or ""),
               waiters=[dict(w) for w in (got.get("waiters") or ())],
               wait_any=dict(got.get("wait_any") or {}),
               waiting_for=[str(x) for x in (got.get("waiting_for") or ()) if str(x)])
    if not checked:
        out["why"] = (f"读不到 {tid} 是不是静默（{got.get('reason') or '没给原因'}）"
                      "⇒ 不许销（fail-closed）")
    elif not out["silent"]:
        out["why"] = _refusal_why(got, tid)
    return out


def _retirable(one: Mapping[str, Any], cand: Any) -> bool:
    """这一节点在"销完之后"会不会是静默（闭包用；判据仍是 ``retire_state_of``）。

    - 已经静默 ⇒ 是；
    - 读不到 ⇒ 否（fail-closed，不猜）；
    - 待机、但名下没有自己的时钟等待、且 ``waiting_for`` 的那几个子全在候选里
      ⇒ 子销完之后它就静默了（这正是 ``_auto_retire_ready`` 靠"销一轮再读一轮"
      发现的那件事，这里只读地把它算出来）；
    - 其余（在飞 / 挂着自己的 timer / 等任意计时器）⇒ 否。
    """
    if one.get("silent") is True:
        return True
    if one.get("checked") is not True or one.get("silent") is None:
        return False
    if str(one.get("state") or "") != "standby":
        return False
    if one.get("waiters"):
        return False
    if dict(one.get("wait_any") or {}).get("requested"):
        return False
    waiting = [str(x) for x in (one.get("waiting_for") or ()) if str(x)]
    return bool(waiting) and set(waiting) <= set(cand)


def ready_now(cond: Any, root: str, order: list[str]) -> dict[str, Any]:
    """当前这一拍真的可销的节点（逐父读 ``retire_ready``，只读）。

    返回 ``{"checked", "ready": {task_id: {task_id, owner, role}}, "info": {...},
    "problems": []}``。``info`` 是每个被读过就绪读数的节点（不只候选）——
    ``plan_retire`` 的闭包要用它的 ``branch`` / ``items_open`` / 逐条 ``expects``
    与静默那一格（``retire_state_of``）。

    「可销」现在是两个事实的合取（2026-12-01，R1）：

    1. 结构上就绪：``branch == "waiting_no_children"`` 且名下无未消项；
    2. 实物上静默：``retire_state_of.silent is True`` —— 与 ``Secretary.retire``
       的静默闸同一格。挂着 timer 的待机节点在这一格是 False，于是它不进候选，
       ``kept`` 里逐条写写口那句原话（真机 paper-rewrite-2 的 6 个 standby+timer）。
    """
    out: dict[str, Any] = {"checked": True, "ready": {}, "info": {},
                           "problems": []}
    parents = [str(root)] + [str(t) for t in order if str(t) and str(t) != str(root)]
    snap = _activity_snapshot(cond)
    for pid in parents:
        try:
            got = cond.retire_ready(pid)
        except Exception as exc:  # noqa: BLE001 —— 一层读不成不许带走其余
            out["problems"].append(f"{pid} 的就绪读数没查成（{type(exc).__name__}: {exc}）")
            continue
        if not got.get("checked"):
            out["problems"].append(f"{pid} 的就绪读数没查成（{got.get('reason')}）")
            continue
        for item in got.get("ready") or []:
            tid = str(item.get("task_id") or "")
            if not tid:
                continue
            reading = dict(item.get("reading") or {})
            silence = _silence_of(cond, tid, snap)
            info = {"branch": str(item.get("branch") or ""),
                    "items_open": int(reading.get("items_open") or 0),
                    "items_open_ids": [str(x) for x in (reading.get("items_open_ids") or [])],
                    "items_open_expects": {str(k): str(v) for k, v in
                                           dict(reading.get("items_open_expects") or {}).items()},
                    "items_open_states": {str(k): str(v) for k, v in
                                          dict(reading.get("items_open_states") or {}).items()},
                    "checked": bool(silence.get("checked")),
                    "silent": silence.get("silent"),
                    "state": str(silence.get("state") or ""),
                    "state_label": str(silence.get("state_label") or ""),
                    "silence_why": str(silence.get("why") or ""),
                    "waiters": list(silence.get("waiters") or ()),
                    "wait_any": dict(silence.get("wait_any") or {}),
                    "waiting_for": list(silence.get("waiting_for") or ()),
                    "owner": str(pid), "role": str(item.get("role") or "")}
            # 同一节点只应出现在它父的那一次读数里；重复时保留第一次（确定性）。
            out["info"].setdefault(tid, info)
            if (info["branch"] == "waiting_no_children" and info["items_open"] == 0
                    and info.get("silent") is True):
                out["ready"][tid] = {"task_id": tid, "owner": info["owner"],
                                     "role": info["role"]}
    return out


def _activity_snapshot(cond: Any) -> dict[str, Any] | None:
    """一次 ``activity_snapshot``（整个子树的静默判定共用；读不成 ⇒ None，逐节点读）。"""
    fn = getattr(cond, "activity_snapshot", None)
    if not callable(fn):
        return None
    try:
        got = fn()
    except Exception:  # noqa: BLE001 —— 快照读不成退回逐节点读（判据不变）
        return None
    return dict(got) if isinstance(got, Mapping) else None


def _children_map(order: list[str], parent_of: Mapping[str, str]) -> dict[str, list[str]]:
    kids: dict[str, list[str]] = {}
    for tid in order:
        pid = str(parent_of.get(tid) or "")
        if pid:
            kids.setdefault(pid, []).append(tid)
    return kids


def _kept_why(info: Mapping[str, Any]) -> str:
    # 静默那一格排在最前：写口（`Secretary.retire`）先过静默闸，拒信也先说这一句。
    # 把它排在"未消项"之后会让收工门说"去 ack"，而 final 闸说"它还会醒过来" ——
    # 同一现场两句下一步（真机 paper-rewrite-2 就是这么把 M 引到销号上的）。
    if info.get("silent") is not True:
        why = str(info.get("silence_why") or "")
        if why:
            return why
        if info.get("silent") is None:
            return "读不到它是不是静默 ⇒ 不许销（fail-closed）"
        return f"{info.get('state_label') or info.get('state') or '不是静默'} ⇒ 不许销"
    branch = str(info.get("branch") or "")
    if int(info.get("items_open") or 0) > 0:
        return f"名下还有 {int(info['items_open'])} 条未消项"
    if branch == "active":
        return "它自己还在跑"
    if branch == "waiting_with_children":
        return "名下还有没销的子代理"
    if not branch:
        return "就绪读数里没有这一项"
    return f"branch={branch}（不是静默且无未消项）"


def plan_retire(cond: Any, root: str, retire: Mapping[str, Any] | None = None
                ) -> dict[str, Any]:
    """只读投影：收尾前自动收尾会销哪些、作废哪些、留哪些、销完这一支干不干净。

    ``retire`` 是 ``retire_integrity`` 的读数（用来知道"还在册的节点"是哪些）。
    返回 ``{"checked", "would_retire": [task_id…], "would_void": [{task_id, item_ids}…],
    "kept": [{task_id, why}…], "problems": [], "reason": "", "projected_complete": bool}``。
    """
    out: dict[str, Any] = {"checked": False, "would_retire": [], "would_void": [],
                           "kept": [], "problems": [], "reason": "",
                           "projected_complete": False}
    snapshot = dict(retire) if isinstance(retire, Mapping) else {}
    if not snapshot.get("checked"):
        out["reason"] = ("retire_integrity 自己没查成 ⇒ 收尾前自动收尾会销哪些也算不出来"
                         "（不是「没有可销的」）")
        return out
    try:
        got_order = cond.subtree_postorder(root)
    except Exception as exc:  # noqa: BLE001 —— 读不到就留给 M，不猜
        out["reason"] = f"子树次序读不成（{type(exc).__name__}: {exc}）"
        return out
    if not got_order.get("checked"):
        out["reason"] = f"子树次序没查成（{got_order.get('reason')}）"
        return out
    order = [str(t) for t in (got_order.get("order") or []) if str(t)]
    parent_of = dict(got_order.get("parent_of") or {})
    roster = [str(n.get("task_id") or "") for n in (snapshot.get("nodes") or [])
              if str(n.get("task_id") or "")]
    now = ready_now(cond, root, order)
    out["problems"] = list(now["problems"])
    info = dict(now["info"])
    # 没有作废口 ⇒ "只剩 ack" 那一档投影不出来（留给 M 自己按拒信处置；不折成
    # "没有可销的"，也不把它写成"没查成" —— 这一档是"这一版 conductor 没接那一口"）。
    can_void = callable(getattr(cond, "void_items", None))
    kids = _children_map(order, parent_of)
    # 候选 = 无未消项的静默节点 ＋ 名下只剩 ack 通知的静默节点（销号后作废那几条）。
    # 「静默」读的是写口那一格（`retire_state_of`）：挂着 timer 的待机节点不进候选，
    # 否则投影会把它算成"会销掉"，而 final 闸的 `Secretary.retire` 会拒掉它
    # （真机 paper-rewrite-2：投影说 162 个全能销，实物还有 8/163 在册）。
    cand: set[str] = {tid for tid, one in info.items()
                      if one["branch"] == "waiting_no_children" and one["items_open"] == 0
                      and _retirable(one, ())}
    void_plan: dict[str, list[str]] = {}
    for tid in roster:
        one = info.get(tid)
        if not one or one["branch"] != "waiting_no_children" or one["items_open"] == 0:
            continue
        if not _retirable(one, ()):
            continue
        ids = voidable_items(one) if can_void else []
        if ids:
            cand.add(tid)
            void_plan[tid] = ids
    for _round in range(MAX_ROUNDS):
        added = False
        for tid in roster:
            if tid in cand:
                continue
            one = info.get(tid)
            if not one:
                continue
            ids = voidable_items(one) if can_void else []
            if one["items_open"] != 0 and not ids:
                continue
            if one["branch"] == "waiting_no_children":
                if not _retirable(one, cand):
                    continue
                cand.add(tid)
                if ids:
                    void_plan[tid] = ids
                added = True
            elif one["branch"] == "waiting_with_children":
                left = [c for c in kids.get(tid, ()) if c in roster and c not in cand]
                if not left and _retirable(one, cand):
                    cand.add(tid)
                    if ids:
                        void_plan[tid] = ids
                    added = True
        if not added:
            break
    index = {tid: i for i, tid in enumerate(order)}
    out["would_retire"] = sorted(cand, key=lambda t: (index.get(t, 10 ** 6), t))
    # 已销号但名下还有未消项的（`retire_integrity.dirty`）：那一档不用再销号，只用作废。
    dirty_plan: dict[str, list[str]] = {}
    dirty_left: list[dict[str, str]] = []
    for cell in (snapshot.get("dirty") or []):
        tid = str(cell.get("task_id") or "")
        ids = dirty_voidables(cell) if can_void else []
        if ids:
            dirty_plan[tid] = ids
        elif tid:
            dirty_left.append({"task_id": tid, "why": (
                f"已经销号，可名下还有 {int(cell.get('open_items') or 0)} 条未消项"
                "（不是「已被停止翻成 block 的 ack 通知」⇒ 不许自动作废）")})
    out["would_void"] = [{"task_id": tid, "item_ids": list(void_plan[tid])}
                         for tid in out["would_retire"] if tid in void_plan]
    out["would_void"].extend({"task_id": tid, "item_ids": list(ids), "retired": True}
                             for tid, ids in dirty_plan.items())
    out["kept"] = [{"task_id": tid, "why": _kept_why(info.get(tid) or {})}
                   for tid in roster if tid not in cand] + dirty_left
    out["checked"] = not out["problems"]
    out["projected_complete"] = bool(
        out["checked"] and not out["kept"] and not dirty_left)
    if not out["checked"]:
        out["reason"] = "；".join(out["problems"][:3])
    elif not out["projected_complete"]:
        out["reason"] = ("收尾前自动收尾之后 retire 仍不干净："
                         + "、".join(f"{k['task_id']}（{k['why']}）"
                                    for k in out["kept"][:6])
                         + (f" 等 {len(out['kept'])} 个" if len(out["kept"]) > 6 else ""))
    return out


def project_retire(cond: Any, root: str,
                   retire: Mapping[str, Any] | None) -> dict[str, Any]:
    """把 ``retire_integrity`` 的读数换成"收尾前自动收尾之后"的那一份（只读）。

    - 已经干净 ⇒ 原样返回，``projected=False``（不需要投影）；
    - 不干净但所有还在册的节点都是候选（含"销号后作废 ack 通知"那一档）、且没有
      ``dirty`` ⇒ ``complete=True`` + ``projected=True``，并逐条写明"会销哪些、
      会作废哪几条"；
    - 有未消项（且不是只剩 ack 通知）/ 还在飞 / 读不成 ⇒ ``complete=False`` + 逐条
      点名（反真空：不许把"还有未消项"投影成干净）。
    """
    base = dict(retire) if isinstance(retire, Mapping) else {}
    if not base.get("checked"):
        base.setdefault("projected", False)
        return base
    if base.get("complete"):
        base.update(projected=False, complete_before_auto_retire=True,
                    auto_retire={"checked": True, "would_retire": [], "would_void": [],
                                 "kept": [],
                                 "problems": [], "reason": "这一支已经干净，无需自动收尾"})
        return base
    plan = plan_retire(cond, root, base)
    auto = {"checked": bool(plan.get("checked")),
            "would_retire": list(plan.get("would_retire") or []),
            "would_void": list(plan.get("would_void") or []),
            "kept": list(plan.get("kept") or []),
            "problems": list(plan.get("problems") or []),
            "reason": str(plan.get("reason") or "")}
    base["complete_before_auto_retire"] = False
    base["projected"] = bool(plan.get("projected_complete"))
    base["auto_retire"] = auto
    void_n = sum(len(x.get("item_ids") or []) for x in auto["would_void"])
    void_text = ("，并把 "
                 + "、".join(f"{x['task_id']} 名下的 {len(x['item_ids'])} 条 ack 通知"
                            for x in auto["would_void"][:6])
                 + " 作废（收件人已销号 ⇒ 叫不醒）") if auto["would_void"] else ""
    if base["projected"]:
        base["complete"] = True
        base["reason"] = (
            "收尾前自动收尾会销掉这些静默的节点："
            + "、".join(auto["would_retire"][:8])
            + (f" 等 {len(auto['would_retire'])} 个" if len(auto["would_retire"]) > 8 else "")
            + void_text + (f"（共 {void_n} 条）" if void_n else "")
            + " ⇒ 销完之后这一支就干净了（这是只读投影，真正销号在 final 闸）")
    else:
        base["complete"] = False
        base["reason"] = ("retire 不干净：" + str(plan.get("reason") or "还有节点没销"))
    return base


def delivery_risk(retire: Mapping[str, Any] | None, *,
                  programs_ok: bool = True, programs_checked: bool = True
                  ) -> dict[str, Any]:
    """这一趟会不会零交付：``ok`` / ``would_refuse`` / ``unknown``。

    现场（真机 paper-rewrite-2，2026-12-01）：``conductor.closing`` 报
    ``can_close=true``、八格 7 pass，8 分钟后 final 连拒三次、整趟 ``no_result`` ——
    论文与台账都在、交付物为零。收工读数当时没有一格回答"这一趟会不会零交付"。

    这一格问的就是那一句，判据与 ``closing_verdict`` / ``final`` 闸同一份：

    - ``ok``：``retire.checked`` 且 ``complete``（已经含"待机 + timer 不许销"那一档），
      且程序那一格没有在跑（``programs_ok``）⇒ final 会收；
    - ``would_refuse``：会拒。``named`` 逐号点名"还挂在册的号"（收尾之后仍在册的：
      投影那一侧只看 ``auto_retire.kept``，实物那一侧看 ``nodes`` / ``dirty``），
      ``reason`` 是 retire 那一句原话（或程序那一句）；
    - ``unknown``：``retire`` 没喂进来 / 没查成 ⇒ 不知道，不是 ``ok``。

    为什么 `programs_checked=False` 不折成 ``would_refuse``：final 闸对"程序那一格没
    查成"只留痕、不拦（见 `_final_gate_reading` 的第 ③ 条），这一格与它同口径 ——
    "没查成"在 ``ok`` 与 ``would_refuse`` 之间不许二选一。
    """
    got = dict(retire) if isinstance(retire, Mapping) else {}
    out: dict[str, Any] = {"state": "unknown", "checked": False, "complete": False,
                           "would_refuse": False, "named": [], "reason": ""}
    if retire is None:
        out["reason"] = ("retire_integrity 没喂进来 ⇒ 这一趟会不会零交付算不出来"
                         "（不是 ok，也不是 would_refuse）")
        return out
    if not got.get("checked"):
        out["reason"] = (f"retire_integrity 没查成（{got.get('reason') or '没给原因'}）"
                         "⇒ 这一趟会不会零交付算不出来")
        return out
    out["checked"] = True
    complete = bool(got.get("complete"))
    out["complete"] = complete
    if complete and (programs_ok or not programs_checked):
        out["state"] = "ok"
        return out
    # 「还挂在册的号」只数收尾之后仍在册的：
    #   · 收工门喂进来的是 `project_retire` 的投影（`auto_retire` 里带 `would_retire`）——
    #     那些会被销掉的节点不许点名（它们不是"还挂在册"），只剩 `kept` 与 dirty 里的；
    #   · final 闸喂进来的是实物读数（`auto_retire` 带 `retired`）：`nodes` / `dirty`
    #     就是真的还在册。
    auto = dict(got.get("auto_retire") or {})
    if "would_retire" in auto:
        leftover = [dict(x) for x in (auto.get("kept") or ())]
    else:
        leftover = ([dict(x) for x in (got.get("nodes") or ())]
                    + [dict(x) for x in (got.get("dirty") or ())])
    named: list[str] = []
    for one in leftover:
        tid = str((one or {}).get("task_id") or "")
        if tid and tid not in named:
            named.append(tid)
    out["state"] = "would_refuse"
    out["would_refuse"] = True
    out["named"] = named
    if complete and not programs_ok:
        out["reason"] = ("名册已经干净，但这一支名下还有程序在跑 ⇒ final 闸会拒"
                         "（先 `program.stop` 或等它自己结束）")
    else:
        out["reason"] = str(got.get("reason") or "retire 不干净 ⇒ final 闸会拒")
    return out
