"""取消语义（四条纪律）。

## 为什么取消要单独一个模块

因为它是跨层的东西：主控要能取消、调度器要把取消传进每个在飞任务、
每个 handler 要在关键点 `raise_if_cancelled()`。把它们各写一份的后果是
"取消只对某一层生效" —— 而那种失效不会报错，只会表现为"点了停止之后，
有三个任务还在跑"。

## 四条纪律（照 DSH 的设计）

1. 一个共享 signal 覆盖所有在飞与待启动的任务（不是逐个取消 —— 逐个会漏）。
   实现形态：`CancelToken` 是一个对象，`Conductor` 把它同时交给
   `scheduler.run_waves` 与每一次 `summon`。于是"漏掉一个在飞任务"这件事
   在结构上不可能发生：那个任务读的是同一个 token。
2. 终态先到先得：`ended_at` 一旦写下就不再改写。
   本模块的对应物是 `cancel()` 的幂等 + first-wins：第二次取消不改变
   第一次的 reason。为什么连 reason 都不能改：reason 会被写进台账的 `detail`，
   而"为什么停的"必须只有一个答案 —— 两个答案等于没有答案。
3. 每个 start 事件有且仅有一个 end 事件：即使是被强杀或抛异常的任务，
   也必须合成一个 `cancelled` 的 end（否则台账里会有永远"在跑"的僵尸）。
   这一条由 `Conductor.dispose()` 与 `finish()` 负责实现，本模块提供
   "到底有没有被取消"的唯一判据（`token.cancelled`）。
4. 取消后不自动重试，并把结果记成 unknown outcome：
   一个被中途砍掉的实验可能已经写了半张表，声称它"失败"是过度声称。
   实现形态：`Reason` 里带 `outcome_known=False`，而 `Conductor` 把它写进
   `detail`（"因 dispose 而终止，结果未知"）。

## 三态纪律在这里的落点

`cancelled` 是 `bool`（不是 `None`）—— "取消了没有"这个问题永远有答案
（有 / 没有），不存在"没查"。但为什么取消（`reason`）在没取消时是 `None`：
"没有理由"与"理由是空字符串"必须能区分。
"""

from __future__ import annotations

import contextvars
import datetime
import subprocess
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Sequence
from .cancellation_token import (  # noqa: F401 — 实现在 cancellation_token.py
    CANCEL_BY_VALUES, CANCEL_CODES, CancelReason, CancelRequested, CancelToken,
    _kill, _wall_at, _wall_now, detail_of,
)



# ---------------------------------------------------------------- 取消要到达 handler
#
# `LocalBackend.call` 的签名收下了 `token: CancelToken`，但末行是 `return fn(**given)`
# —— token 收下就扔了，于是已经在跑的任务不会被取消，只有还没进 summon 的那一个被取消。
#
# ## 修法（口径：把 signal 送到两个真正的执行面上）
#
# 1. handler：`LocalBackend.call` 在调用期间把 token 放进一个 `ContextVar`，
#    handler 通过 `current_token()` / `raise_if_cancelled()` 读它。
#    为什么用 ContextVar 而不是给实例挂属性：`resolve(role)` 是按角色缓存实例的，
#    两个并发调用会共享同一个对象 ⇒ 挂实例属性会让 A 的 token 被 B 覆盖（静默串味）。
#    ContextVar 按执行上下文隔离，正是这里要的语义。
# 2. 子进程：`run_cancellable()` 起进程并注册到 token 自己的出生表上；
#    `cancel()` 会立刻杀掉所有已注册的子进程（formalgw 的 Lean、以及将来任何
#    "调用方决定内容"的子进程）。为什么必须由 `cancel()` 主动杀而不是等 handler
#    下一次检查：一个正在跑 600 秒的 Lean 检查，协作式取消只能等到它跑完 ——
#    那不是"按了停止也停不下来"的修复。
#
# 三态纪律在这里的形态：`run_cancellable` 在取消时返回 `cancelled=True`
# （既不是 `timed_out`，也不是普通的非零退出码），而调用方必须把它读成
# "没查成" —— 它与"超时"的处置不同（超时是加时间，取消是有人喊停）。

#: 当前执行上下文里的取消 token；`LocalBackend.call` 在调用 handler 期间设置它。
_CURRENT_TOKEN: contextvars.ContextVar["CancelToken | None"] = contextvars.ContextVar(
    "agentflow_cancel_token", default=None
)

#: `run_cancellable` 等待子进程时每一段的长度（秒）。见那里的注释：
#: 一次等到超时会让"在长超时下被取消"这件事晚 `timeout_sec` 才被发现；
#: 分段等待让它在段结束时就返回。这个值越小，取消越灵敏、轮询越密。
_CANCEL_POLL_SEC: float = 0.05

#: 杀掉子进程之后，把管道抽干净最多再等多久（秒）。见 `_drain_after_kill`。
#:
#: 为什么要一个值而不是"等到 EOF"：被杀之后输出通常几十毫秒就抽完了，而这个上限
#: 只在"管道写端被孙子进程握着"那种病态形态下才真的花掉。2 秒足够抽干，又不至于
#: 让每一次超时的 Lean 检查白白多等。
_KILL_GRACE_SEC: float = 2.0


def current_token() -> "CancelToken | None":
    """当前 handler 执行上下文里的 token（不在 handler 里时是 `None`）。

    返回 `None` 是诚实的："没有取消信号"与"有信号且没取消"是两件事，
    把它折叠成一个默认 token 会让"这段代码从来没被接进取消面"永远看不见。
    """
    return _CURRENT_TOKEN.get()


def current_reason_text() -> str:
    """取消理由的人可读文本；没 token 或没取消时返回空串。"""
    tok = _CURRENT_TOKEN.get()
    if tok is None:
        return ""
    r = tok.reason
    return detail_of(r) if r is not None else ""


def raise_if_cancelled() -> None:
    """handler 关键点的协作式检查（模块级形态，供没有实例的地方调用）。

    与 `CancelToken.raise_if_cancelled` 逐字同一个判据，只是从当前上下文取 token；
    没有 token 时什么都不做（不抛）：那说明这段代码跑在取消面之外，
    而"投递一个假信号"比"没有信号"更糟。
    """
    tok = _CURRENT_TOKEN.get()
    if tok is not None:
        task_id = _ambient_task_id()
        if task_id and hasattr(tok, "raise_if_cancelled_for"):
            tok.raise_if_cancelled_for(task_id)
        else:
            tok.raise_if_cancelled()


def _ambient_task_id() -> str:
    """当前 handler 的台账号（由 `Conductor.LocalBackend.call` 挂在 ContextVar 上）。

    取消的作用面需要它：子树停只该让那一支里的 handler 抛。读不到 ⇒ 空串
    （退回"只看全局取消"的老口径，不猜）。
    """
    try:
        from .conductor import current_task_id

        return str(current_task_id() or "")
    except Exception:  # noqa: BLE001 —— 导入期/上下文外读不到 ⇒ 空串
        return ""


def run_cancellable(
    cmd: Sequence[str], *,
    cwd: str | None = None,
    timeout_sec: float,
    token: "CancelToken | None" = None,
    stdin_devnull: bool = True,
    workspace: str | None = None,
    purpose: str = "",
    task_id: str = "",
) -> dict:
    """起一个可被取消的子进程，返回与 `formalgw._default_run` 同形的 dict。

    返回值多两个键（`_normalize_run` 会忽略它们，但调用方要读）：
    `cancelled: bool` 与 `timed_out: bool`。取消时 `cancelled=True` 且
    `timed_out=False` —— 两者都落在"没查成"那一档，但处置不同：
    "超时"是给它更多时间，"取消"是有人喊了停、不该重试。

    实现：`Popen` + `communicate(timeout=...)`，并在 `finally` 里把进程从
    token 的出生表摘掉。取消不靠轮询：`CancelToken.cancel()` 会主动 kill
    已注册的进程（杀子进程那一步的唯一实现在 `cancellation_token` 模块里），
    所以这个函数等到的是"进程被杀"，
    而不是"下一次轮询发现取消了"。

    ## 程序计时器

    「运行一个程序时会自动启动一个计时器，程序运行完成时计时器会返回」。所以起进程
    之前先 `clock.program_span(...)` 登记一条 `kind="program"` 的计时器，进程结束时
    它收口并带上结局（`exited` / `timed_out` / `killed`）、耗时与退出码。读数在
    `clock.programs(workspace)`：`program` / `argv_digest` / `pid` / `state` /
    `elapsed_sec` / `exit_code`。

    `workspace` 不给时用 `clock.current_workspace()`（循环/装配期挂上的那个）；
    两者都没有时程序照跑，但会留一条"没登记"的读数（`programs()["unbooked"]`）。
    """
    tok = token if token is not None else _CURRENT_TOKEN.get()
    # 作用域：显式给的最优先；否则读当前 handler 的台账号（子树停只杀那一支的进程）。
    owner = str(task_id or "") or _ambient_task_id()

    def _cancelled_now() -> bool:
        if tok is None:
            return False
        ask = getattr(tok, "cancelled_for", None)
        if owner and callable(ask):
            return bool(ask(owner))
        return bool(getattr(tok, "cancelled", False))

    if tok is not None:
        ask = getattr(tok, "raise_if_cancelled_for", None)
        if owner and callable(ask):
            ask(owner)                 # 已经取消了就别起了（只判我这一支）
        else:
            tok.raise_if_cancelled()
    from . import clock as CLK

    program = str(cmd[0]) if cmd else ""
    with CLK.program_span(program=program, argv=list(cmd),
                          workspace=(workspace or CLK.current_workspace() or None),
                          where="cancellation.run_cancellable",
                          purpose=(purpose or "等外部程序退出（可取消的子进程）")) as prog:
        kwargs: dict[str, Any] = {}
        if stdin_devnull:
            kwargs["stdin"] = subprocess.DEVNULL
        proc = subprocess.Popen(
            list(cmd), cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace", **kwargs,
        )
        prog.attach_pid(int(getattr(proc, "pid", 0) or 0) or None)
        if tok is not None:
            tok._register_spawned(proc, owner)
        try:
            # 等待必须是分段的，且每一段之后都看一次"这次取消了吗"。
            # 一次 `communicate(timeout=timeout_sec)` 有两个后果：
            #   ① `deadline` 到点与预算耗尽这两条惰性取消路径下，新起的子进程
            #      没有人会 kill，于是这个函数一直等到子进程自己结束；
            #   ② 显式取消时，返回时刻取决于 kill 何时让 `communicate` 解开 ——
            #      而它的超时上限是整个 `timeout_sec`。
            # 现在：每段最多等 `_CANCEL_POLL_SEC`，段后先看取消、再看是不是到点了。
            waited = 0.0
            out = err = ""
            timed_out = False
            while True:
                slice_sec = _CANCEL_POLL_SEC
                if timeout_sec is not None:
                    slice_sec = min(_CANCEL_POLL_SEC, max(0.001, timeout_sec - waited))
                t_call = time.monotonic()
                try:
                    out, err = proc.communicate(timeout=slice_sec)
                    _note_process_wait(time.monotonic() - t_call)
                    break
                except subprocess.TimeoutExpired:
                    _note_process_wait(time.monotonic() - t_call)
                    waited += slice_sec
                    if _cancelled_now():
                        _kill(proc)
                        out, err = _drain_after_kill(proc)
                        return _result(prog, out, err, timed_out=False, cancelled=True,
                                       outcome="killed")
                    if timeout_sec is not None and waited >= timeout_sec:
                        timed_out = True
                        _kill(proc)
                        out, err = _drain_after_kill(proc)
                        break
            if timed_out:
                return _result(prog, out, err, timed_out=True, cancelled=False,
                               outcome="timed_out")
            if _cancelled_now():
                # 取消是在 `communicate` 返回前发生的（kill 由 `cancel()` 发出）⇒
                # 退出码是 -15/-9 那一类，不是检查器对这份输入给出的结论。
                return _result(prog, out, err, timed_out=False, cancelled=True,
                               outcome="killed")
            return _result(prog, out, err, timed_out=False, cancelled=False,
                           outcome="exited", exit_code=int(proc.returncode))
        finally:
            if tok is not None:
                tok._unregister_spawned(proc)


def _result(prog: Any, out: Any, err: Any, *, timed_out: bool, cancelled: bool,
            outcome: str, exit_code: int | None = None) -> dict:
    """收口程序计时器并拼出同形的返回值（四个出口共用；键与键序逐字相同）。"""
    prog.finish(outcome=outcome, exit_code=exit_code)
    return {"exit_code": exit_code, "stdout": out or "", "stderr": err or "",
            "timed_out": timed_out, "cancelled": cancelled,
            "program_timer": prog.reading()}


def _drain_after_kill(proc: "subprocess.Popen", grace: float | None = None) -> tuple[str, str]:
    """杀完之后把管道抽干净 —— 这一等必须带上限，而且必须进等待账。

    为什么必须带上限：`communicate()` 等的是管道 EOF，不是"这个 pid 死了"。
    外部检查器自己会起子进程（Lean 那一族都会），而管道写端被孙子继承 ⇒
    杀掉父进程之后 EOF 仍然等不到，`communicate()` 就一直挂着，超时判据形同虚设，
    而调用方读到的仍是 `timed_out=True`，看不出"它其实没停下来"。

    加档之后：杀完最多再等 `grace` 秒，超过就按"抽不到"给空串，并把进程句柄收掉
    （结局仍由 `prog.finish(outcome=...)` 如实写下 —— 不冒充成功，也不改返回值
    的任何键，`formalgw._normalize_run` 的契约不动）。

    为什么这里的等待要记账（计时类工作一律进主时钟的账）：
    这两处等的都是"子进程 / 管道的 EOF"，不是钟点，所以它们不会被 `Deadline` 掐掉 ——
    "不在任何人的账上、又能挂住 20 秒"正是普查要抓的形态。它们各自记一条
    `kind="external_process"` 的等待（`where` 同一个落点，`waited_for` 分得清是哪一处）：
    量的是实测耗时，不是上限。`GOVERNED_PRIMITIVE_WAITS` 里有本函数的登记，
    于是普查把这两处算"已记账"而不是缺口。
    """
    limit = _KILL_GRACE_SEC if grace is None else float(grace)
    t_call = time.monotonic()
    try:
        out, err = proc.communicate(timeout=limit)
        _note_process_wait(time.monotonic() - t_call,
                           waited_for="_drain_after_kill:communicate(timeout=_KILL_GRACE_SEC)")
        return out or "", err or ""
    except subprocess.TimeoutExpired:
        _note_process_wait(time.monotonic() - t_call,
                           waited_for="_drain_after_kill:communicate(timeout=_KILL_GRACE_SEC)")
        # 管子还被别人握着（孙子进程）。这里刻意不关管道：关它反而更慢 ——
        # Windows 上 `close()` 要等读线程放掉缓冲锁，而读线程正卡在 `read()` 里
        # 等 EOF（关它更慢：Windows 上 `close()` 要等读线程放掉缓冲锁，而读线程正卡在
        # `read()` 里等 EOF）。读线程是 daemon，随管道 EOF 自行结束。
        # 所以只把进程句柄收掉，输出按"抽不到"给空串。
        t_reap = time.monotonic()
        try:
            proc.wait(timeout=1.0)
        except (subprocess.TimeoutExpired, OSError):  # noqa: BLE001 - 收尸失败无所谓：
            # 上面已经把进程杀了，这里等不到只是句柄晚一点被回收；不能因此把一次
            # 已经成立的"取消/超时"改写成异常（那会让调用方读成"没查成"之外的第三态）。
            pass
        _note_process_wait(time.monotonic() - t_reap,
                           waited_for="_drain_after_kill:wait(timeout=1.0)")
        return "", ""


def _note_process_wait(elapsed_sec: float, *,
                       waited_for: str = "communicate(timeout=slice_sec)") -> None:
    """把"这一次等子进程等了多久"记进主时钟那本账（旁路：记账炸了不许带坏等待）。

    阻塞方式刻意不动：`communicate(timeout=…)` 是"进程一退就返回"，换成 sleep 会把
    取消语义（段间看 token）一起毁掉。记的是实测耗时，不是 `slice_sec` 那个上限 ——
    两者相等只是巧合，进程早退时前者远小于后者。

    `waited_for` 说清"是哪一处"在等（轮询那一段 / 杀完之后抽管道那两段）：
    同一本账上三处都用 `where="cancellation.run_cancellable"`（同一个落点），
    靠这一格分开 —— 少了它，"这一笔 2.7 秒是杀之前还是杀之后"就读不出来。
    """
    try:
        from . import clock as CLK

        CLK.note_process_wait(elapsed_sec, where="cancellation.run_cancellable",
                              waited_for=waited_for)
    except Exception:  # noqa: BLE001 - 旁路
        pass
