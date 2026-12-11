# -*- coding: utf-8 -*-
"""“等谁”的探针与判定：把外部读口折成三态的那一层。

## 这个模块为什么存在

2026-11-20 业主「还有超800的？派人拆」⇒ `clock.py` 由底向上拆的第五刀。
`_TARGET_PROBE` 是进程级可变量：`set_target_probe` 重新赋值它，`_probe_read` 读它。
按本仓的纪律「可变量没有跨模块共享，只有归谁所有」，两个写点/读点必须同处一个模块
—— 否则 `from .clock import _TARGET_PROBE` 拿到的是 import 那一刻的快照，
判据装上去的读口会在下一刀里静默失效。

## 装了什么

- `_TARGET_PROBE`：进程内唯一的那一格读口（没接上时是 `None`，三态里的
  `unjudgeable`，绝不折成 `open` / `closed`）；
- `set_target_probe`：唯一写点（装配期由 `tools/clock_tools.register` 接上）；
- `_probe_read`：问一次读口，把返回规整成六格（`checked` / `found` / `closed` /
  `resolved` / `why` / `task_text`）；
- `_judge_target`：把那六格折成 `(closed | open | unjudgeable, resolved, why)`。

## 为什么 `target_state` 不在这里

`target_state` 要 `book()` 才能判 "program:" 那一档，而 `book` / `TimerBook` / `Timer`
在 `clocktimer.py`，且 `Timer.due_reason` 反过来要问 `target_state` —— 四者是一个
运行期成环的整体（见 `clocktimer.py` 模块头）。把 `target_state` 留在这里会造出
`clocktimer -> clockprobe -> clocktimer` 的环，所以它跟着环核走，本模块只留探针。

## 等价性

四块逐字搬移（逐名 AST dump 全等），`clock.py` 原样再导出；所有
`from .clock import set_target_probe` / `_probe_read` 的调用点一个字都没改。
"""

from __future__ import annotations

from .clockrun import (  # noqa: F401 — 这些名字由 clockrun 定义
    _resolve_root,
    is_lifeline,
)

#: "等谁"的读口。工具层在装配期把"台账/名册里这个东西收口了没有"接上。
#:
#: 为什么不在这里直接读 Store / 名册：本模块的纪律是"能被判据单独喂假时钟、单独检查
#: 读数"，不该为了一个查询把 Store 拖进来（与 `set_due_handler` 同一条切法）。
_TARGET_PROBE: Callable[[str, str, str], Mapping[str, Any]] | None = None


def set_target_probe(probe: Callable[[str, str, str], Mapping[str, Any]] | None):
    """接上"等谁"的读口，返回上一个。

    读口的签名是 `probe(workspace, kind, ref) -> dict`，必须回这五格（三态不许折平）：

    - `checked`：这次查成没查成（没有台账/读不成 => False）；
    - `found`：台账/名册里有没有这个东西；
    - `closed`：它收口了没有（`found` 为假时无意义）；
    - `resolved`：解析成的具体对象（`task:t000012` / `agent:D1`），起表时落进台账；
    - `why`：没查成 / 没找到 / 还在跑的理由（读数要能读出"为什么还没到"）。
    """
    global _TARGET_PROBE
    previous = _TARGET_PROBE
    _TARGET_PROBE = probe
    return previous


def _probe_read(workspace: str | Path, kind: str, ref: str) -> dict[str, Any]:
    """问一次"等谁"的读口，把结果规整成五格（三态都在里面）。"""
    probe = _TARGET_PROBE
    if probe is None:
        return {"checked": False, "found": False, "closed": False,
                "resolved": f"{kind}:{ref}",
                "why": "没有接上'等谁'的读口（set_target_probe 还没接）=> 判不了它收口了没有"}
    try:
        got = dict(probe(_resolve_root(workspace), str(kind), str(ref)) or {})
    except Exception as exc:  # noqa: BLE001 - 读口炸了是"没查成"，不是"没到"
        return {"checked": False, "found": False, "closed": False,
                "resolved": f"{kind}:{ref}",
                "why": f"读口抛了 {type(exc).__name__}: {exc}"}
    got.setdefault("resolved", f"{kind}:{ref}")
    got.setdefault("why", "")
    got.setdefault("checked", False)
    got.setdefault("found", False)
    got.setdefault("closed", False)
    #: 被等对象那一行的 task 原文（业主 2026-10-27：等子代理的目的自动用它填）。
    #: 读口拿不到就是空串 —— 空串只表示"这一格没有可用的原文"，不表示"它没有 task"。
    got.setdefault("task_text", "")
    return got


def _judge_target(got: Mapping[str, Any], kind: str, ref: str) -> tuple[str, str, str]:
    """把读口的五格折成 `(三态之一, 解析成的对象, 理由)`。折法见 `target_state`。"""
    resolved = str(got.get("resolved") or f"{kind}:{ref}")
    why = str(got.get("why") or "")
    if not got.get("checked"):
        return ("unjudgeable", resolved, why or "读口说这次没查成")
    if not got.get("found"):
        return ("closed", resolved,
                f"被等对象已不在台账/名册里（{why or '查过了、没有这一行'}）=> 按收口处置")
    if got.get("closed"):
        return ("closed", resolved, why or "它收口了")
    return ("open", resolved, why or "它还在跑")


def deferred_to_its_owner(timer: Any) -> str:
    """这条到点项该不该留给收件人自己投？返回理由（空串 = 现在就投）。

    ## 谁的谁投（REHEARSAL-FLAKE，2026-11-26）

    `fire_due(workspace)` 按工作区扫全部待发计时器、不区分收件人；每个代理的循环都在推
    它，于是"父在等子、子代理的步进点替父把到点项推响"被当成设计优点。但投递是一笔写：
    它落一条 `expects="ack"` 的 notice 板项 + 一条唤醒标记。收件人那一拍如果已经走过了
    `_take_wakes`，这笔投递就落在它这一拍之外 —— 而它随口就是 `final`：板项停在
    `queued`，收件人的号已收工，再也没有任何一拍会渲染它。

    只认 `wait_for` 解析后是 `task:<号>` 的那一档（派活时 `arm_child_waiter` 起的那条）；
    时间类 / 闹钟 / 程序句柄没有这个问题。进程里读不到"正在推时钟的是谁" ⇒ 照旧投
    （三态不许折成"都不投"）。读到的推钟者就是收件人 ⇒ 投。

    ## 收件人已经不在/已收口（2026-12-11 审计 §5-7）

    改前这一支对 `task:` 计时器一律推迟给收件人；而收件人（等待的父）进程没了、行已被
    收成终态，就再也没有"它自己那一拍" —— 别的循环推时钟只会继续 deferred，pending
    永久挂着（`_prune_terminal` 只清终态），"等子"读数永不到点。这里只判"收件人那一行
    还在不在、是不是已经收口"：closed（`_judge_target` 的 closed 含"台账里已经没有这
    一行"）⇒ 不推迟，交给 `clock_tools._deliver_due` 按 `target_closed` 收口（它还会再
    核已销号）。读不成（unjudgeable）照旧推迟 —— "没查成"不许折成"它死了"。
    """
    if is_lifeline(timer):
        return ""
    wait = str(timer.wait_for_resolved or timer.wait_for or "")
    if not wait.startswith("task:"):
        return ""
    recipient = str(timer.task_id or "")
    if not recipient:
        return ""
    try:
        # 惰性 import：conductor 在导入期会拉 clock，模块头写死会成环。
        from .conductor import current_task_id
        caller = str(current_task_id() or "")
    except Exception:  # noqa: BLE001 —— 读不到推钟者不是"没有推钟者"
        return ""
    if not caller or caller == recipient:
        return ""
    recipient_state, _ref, _why = _judge_target(
        _probe_read(timer.workspace, "task", recipient), "task", recipient)
    if recipient_state == "closed":
        return ""
    return (f"这条计时器等的是 {recipient} 的活；投递留给它自己那一拍"
            f"（{caller} 只是替它推了时钟）")
