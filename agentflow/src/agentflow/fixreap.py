# -*- coding: utf-8 -*-
"""义务凭证据收口之后，停掉旧修复链上的等待计时器与旧 F 当前轮（2026-12-20，O7）。

从 `conductor.close_item_by_evidence` 的旁支逻辑抽到这里（不是 `conductor.py` 的
授权判据本体；FC-27 禁改区清单里 `conductor.py` 按整文件登记，这一笔只做收口后的
旁支清理，所以落在本模块、由 `obligations._close_by_evidence` 调）。

现场：O7 t-000002 在 15:33:13 因另一条路径的干净「成立」自动 completed，但 D 的
tm-000072 / tm-000077 仍 pending、F t-000076 仍拿旧稿继续改；后来 D 又开 F
t-000188 / V t-000198，直到 17:03 用户插话才停。这里在义务落成 done 后：
  - 取消 reason 点名该板项、或 wait_for 指向它的 seen_by 任务/子树的 pending timer；
  - 对 fix-defect / fix-reopen / v-resubmit 三族仍在跑的 seen_by 发一次 interrupt
    （只停当前一轮，不递归、不碰队列/祖先）；
  - 无关计时器不动；读不成不反悔收口（返回读数带 why）。
"""
from __future__ import annotations

from typing import Any

def reap_closed_obligation(conductor: Any, item_id: str) -> dict[str, Any]:
    """义务被旁路满足后，停掉还挂在旧修复链上的等待计时器（O7 的 tm-072/077）。

    现场（orientation-7，t-000002）：V 15:33:13 给 000005 的更新稿（sha 6e16a84a）
    判「成立」⇒ 义务 t-000002 按证据 completed；但 D 的 tm-000072/077 还在等旧稿
    的 F t-000076（tm-000077 wait_for=t-000076，而 t-000002.seen_by=t-000076），
    15:32 起的旧链一直跑到 17:05，D 又开 F t-000188 / V t-000198。
    这里在**板项凭证据收口的那一刻**把与它相关的 pending 计时器取消：
      - 计时器的 reason 点名了这个义务（tm-000072 的 reason 写着 板项 t-000002）；
      - 计时器 wait_for 指向义务的 seen_by 任务（t-000076）或它的子任务
        （tm-000077 等的就是 t-000076）；
    取消是证据驱动的：只有这个义务已经 done（上面 `_set_item` 落成）才跑；
    不碰别的计时器。取消后 wait_any 的 pending 为空，等的人会被唤醒去重读盘面。
    返回 `{checked, item_id, targets, cancelled, left, why}`（旁支读数）。
    """
    from .conductor import UNFINISHED_STATUSES

    out: dict[str, Any] = {"checked": False, "item_id": str(item_id or ""),
                           "targets": [], "cancelled": [], "left": [], "why": ""}
    if not str(item_id or "").strip():
        out["why"] = "没有板项号 ⇒ 没东西可清"
        return out
    rows = {str(r.get("task_id") or ""): dict(r)
            for r in conductor.store.rows("tasks")}
    item = rows.get(str(item_id)) or {}
    if str(item.get("expects") or "") != "work":
        out["checked"] = True
        out["why"] = "这条不是要交付的活（expects≠work）⇒ 不动等待计时器"
        return out
    seen = str(item.get("seen_by") or "").strip()
    children: dict[str, list[str]] = {}
    for rid, r in rows.items():
        par = str(r.get("parent_task_id") or "")
        if rid and par:
            children.setdefault(par, []).append(rid)
    subtree: set[str] = set()
    stack = [seen] if seen else []
    while stack:
        cur = stack.pop()
        if not cur or cur in subtree:
            continue
        subtree.add(cur)
        stack.extend(children.get(cur, ()))
    targets = {str(item_id)} | subtree
    out["targets"] = sorted(targets)
    try:
        from . import clock as _CLK

        root = conductor.store.root
        pending = list(_CLK.book(root).pending())
    except Exception as exc:  # noqa: BLE001 —— 读不成不折成"没有计时器"
        out["why"] = f"计时器簿记读不出来（{type(exc).__name__}: {exc}）"
        return out
    out["checked"] = True
    for timer in pending:
        tid = str(getattr(timer, "timer_id", "") or "")
        if not tid:
            continue
        owner = str(getattr(timer, "task_id", "") or "")
        wf = str(getattr(timer, "wait_for", "") or "")
        wfr = str(getattr(timer, "wait_for_resolved", "") or "")
        reason = str(getattr(timer, "reason", "") or "")
        for _prefix in ("task:", "timer:", "clock:", "program:"):
            if wf.startswith(_prefix):
                wf = wf[len(_prefix):]
            if wfr.startswith(_prefix):
                wfr = wfr[len(_prefix):]
        hit = (str(item_id) in reason) or (wf in targets) or (wfr in targets)
        if not hit and owner in subtree and (wf in subtree or wfr in subtree):
            hit = True
        if not hit:
            continue
        timer2, state = _CLK.cancel_timer(root, tid)
        if state == "cancelled" and timer2 is not None:
            out["cancelled"].append(tid)
        else:
            out["left"].append({"timer_id": tid, "state": state})
    # 旧修复链上正在干活的 F（seen_by）也要停：只停它当前那一轮，不碰队列/不递归。
    # 限制在 fix / v-resubmit 这三族；b-register 等行政义务不在这里停 B 的整趟。
    key = str(item.get("input_key") or "")
    out["interrupt"] = {}
    if seen and key.startswith(("fix-defect@", "fix-reopen@", "v-resubmit@")):
        srow = rows.get(seen) or {}
        parent = str(srow.get("parent_task_id") or "")
        if parent and str(srow.get("status") or "") in UNFINISHED_STATUSES:
            try:
                out["interrupt"] = conductor.interrupt_child(
                    parent_task_id=parent, child_task_id=seen, by="conductor",
                    reason=(f"义务 {item_id} 已凭盘上证据收口（干净成立/已入库）"
                            " ⇒ 旧修复/重送链停手，改看现行签；不再改旧稿"))
            except Exception as exc:  # noqa: BLE001 —— 停旧活是旁支；不许反悔收口
                out["interrupt"] = {"ok": False, "code": "exception",
                                    "why": [f"{type(exc).__name__}: {exc}"]}
    out["why"] = (f"义务 {item_id} 已凭证据收口：取消旧等待计时器 "
                  f"{len(out['cancelled'])} 条" +
                  (f"（{'、'.join(out['cancelled'][:6])}）" if out["cancelled"] else "") +
                  ("；已叫停旧 seen_by 任务当前轮" if out["interrupt"].get("accepted") else ""))
    return out
