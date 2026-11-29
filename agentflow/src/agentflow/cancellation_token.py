# -*- coding: utf-8 -*-
"""取消令牌本体（从 `cancellation.py` 逐字搬出；入口按名字回引）。

## 为什么单独成文件

`cancellation.py` 越过 800 行软基线（业主口径：不许抬体量软基线）。按依赖方向切一刀：
本模块只放「取消这件事的状态与判据」——`CancelRequested` / `CancelReason` /
`CancelToken` / `detail_of` 与两个受控词表；入口只留编排（ContextVar 的读写口与
`run_cancellable` 那条起进程的路）。入口在本文件定义完之后才 import，所以环上的
名字（`_kill` / `detail_of`）在调用那一刻一定在。

## 搬的是字节

函数与类逐字未动（`temp/closeE/probe_equiv.py` 按 AST 逐名对拍）；入口照旧按
原名字回引，`dir(cancellation)` 的公开面一个字不变。
"""

from __future__ import annotations

import datetime
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Mapping


def _wall_now() -> str:
    """墙钟时刻（ISO，带本机时区）。只做读数，不参与判定。"""
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def _wall_at(seconds: float) -> str:
    """`seconds` 秒之后的墙钟时刻（只做读数；真正的到期判定用单调时钟）。"""
    return (datetime.datetime.now().astimezone()
            + datetime.timedelta(seconds=max(0.0, float(seconds)))
            ).isoformat(timespec="seconds")


class CancelRequested(Exception):
    """协作式取消信号。

    它不是错误。`Conductor` 抓到它之后写的是
    `status="cancelled"`（不是 `failed`）—— 见 `schema.TASK_STATUSES` 的说明：
    `done` 与 `failed`/`cancelled` 必须分开，否则无法回答"这条结论是在一次
    成功完成的召唤里产出的、还是在一次崩溃里被顺手写下的"。

    继承 `Exception` 而不是 `BaseException`：它需要能被普通的
    `except Exception` 边界捕获（否则会穿过 `finish()` 的兜底逻辑，
    让任务永远停在 running —— 一个僵尸）。
    """

    def __init__(self, reason: str = "cancelled") -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class CancelReason:
    """一次取消的完整理由。没有任何字段可以是"猜的"。"""

    #: 受控的原因词。自由文本的原因无法统计，也无法被 verify 检查。
    code: str
    #: 人可读的补充说明。
    detail: str = ""
    #: 结果是否已知。被中途砍掉的任务它必须是 False ——
    #: 一个跑了一半的实验可能已经写了半张表，声称它"失败"是过度声称。
    outcome_known: bool = False
    #: 谁发起的取消。取值见 `CANCEL_BY_VALUES`（不是硬枚举，理由见那里）。
    by: str = "unknown"

    def __post_init__(self) -> None:
        """`code` 必须是受控词表里的一员。

        ## 为什么这一条必须在这里，而不是只在 `Conductor._signal_stop` 里

        `_signal_stop` 早就有 `if code not in CANCEL_CODES: raise ValueError(...)`
        —— 但那只覆盖编排层那一个入口。`CancelReason` 是公开的值对象，
        任何地方都能直接构造它，所以不在这里校，编外的 code 就会被原样记下。

        词表自己的 docstring 写着"自由文本的原因无法统计，也无法被 verify 检查"
        —— 那句话只有在对所有构造路径成立时才是真的。同一族的 `policy.Refusal`
        在 `__post_init__` 里就拒词表外的值，`CancelReason` 必须同一条强度：
        同一件纪律两种强度，正是本项目点名的"同一件事两个落位"的形态。

        ## 只校 `code`，刻意不校 `by`

        `by` 回答的是"谁喊的停"，它是一个审计标签：`Conductor.cancel(..., by=...)`
        是公开参数，调用方用自定义标签标自己是谁（`tests/test_cancellation.py`
        里有 `by="caller-1"` 这类用法，`CANCEL_BY_VALUES` 的注释逐字写明
        "不是『别人不许传别的』的闸门"）。把 `by` 也锁成枚举会让审计信息变少
        —— 抓一条缺陷的时候不许顺手砍掉另一条已登记的约定。
        """
        if self.code not in CANCEL_CODES:
            raise ValueError(
                f"CancelReason.code={self.code!r} 不在受控词表 {CANCEL_CODES} 里。"
                "取消的理由必须可枚举：自由文本的原因无法被统计，也无法被 verify 检查"
                "（`G-10`）。若这是一个新的、真实的停止来源，请先把它登记进 "
                "`CANCEL_CODES` 并写出它的产出点；不要用自由文本绕过词表。"
            )

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "detail": self.detail,
            "outcome_known": self.outcome_known,
            "by": self.by,
        }


#: 受控的取消原因。与 `schema.REFUSAL_REASONS` 分开：拒绝是策略的决定，
#: 取消是外部的决定（人按了停止、时间到了、钱花光了）。
CANCEL_CODES: tuple[str, ...] = (
    "user",              # 人/调用方显式取消
    "deadline",          # 墙钟截止
    "budget",            # 钱花光了（`budget` 注册表 / M 主动喊停）—— 不是 token
    "dispose",           # Conductor 被销毁
    "cancelled",         # 未分类（不要用它：它等于没写原因）
)

#: `CancelReason.by` 的受控词表：本模块与 `Conductor` 自己会产出的那些取值。
#:
#: 与 `CANCEL_CODES` 是两个字段、两件事，不许互换：
#: `code` 回答"为什么停"（封闭词表，`Conductor._signal_stop` 会拒绝词表外的 code）；
#: `by` 回答"谁喊的停"，它是一个审计标签。
#:
#: 为什么 `by` 刻意不做成硬枚举（与 `code` 不同）：
#: `Conductor.cancel(..., by=...)` 是公开参数，调用方用它标自己是谁
#: （`tests/test_cancellation.py` 里就有 `by="caller-1"` / `by="t1"` 这类
#: 调用方自定义标签）。把它锁成枚举会拒掉合法的调用方，并且会让"谁喊的停"
#: 这条审计信息变少，而不是变准。所以这里是"我们自己产出哪些值"的登记，
#: 不是"别人不许传别的"的闸门。
#:
#: 每一条的产出点（改这里时同改，`tests/test_cancellation.py` 有对齐用例）：
#:   unknown            —— `CancelReason.by` 的默认值（没记谁喊的）
#:   user               —— `Conductor.cancel` 的默认 `by="user"`
#:   deadline           —— `CancelToken.reason` 的惰性路径 + `Conductor` 的 `_signal_stop("deadline", ...)`
#:   budget             —— `agent_loop` 的美元预算停止点（`by="budget"`；不再由
#:                         `CancelToken` 的 token 预算产出）
#:   conductor.dispose  —— `Conductor.dispose` 合成终态时
CANCEL_BY_VALUES: tuple[str, ...] = (
    "unknown",
    "user",
    "deadline",
    "budget",
    "conductor.dispose",
)


class CancelToken:
    """一个可以被多方共享的取消开关。

    ## 线程安全

    `Conductor` 会在主线程 `cancel()`，而 `scheduler` 的工作线程在读
    `cancelled`。所有读写都在同一把 `threading.Lock` 里 ——
    不加锁的后果不是"偶尔读到旧值"那么轻：CPython 里 `bool` 赋值是原子的，
    但"先设 flag 再设 reason"是两步，中间被读到就会得到一个
    "已取消但没有理由"的状态，而那个状态会被写进台账。

    ## 可选上限

    - `deadline`（单调时钟的绝对时刻）：到点后 `cancelled` 自己变 True，
      不需要任何人来按按钮。为什么用 `time.monotonic` 而不是墙钟：
      系统时间被 NTP 往回拨时，墙钟会让"到点"变成"还没到"（或反之），
      而这种抖动在测试里表现为偶发失败。

    `token_budget` 这一格不存在：本仓「不卡 token，只卡总花销的钱」。
    不许把它做成强杀路径（`_tokens_used >= _token_budget` ⇒ `cancelled`）：
    那会把"想得多"变成一种过错。`tokens_used` 仍然记（`consume_tokens`），
    它只是读数，不再有任何一处在它上面说"停"。
    钱的闸门在 `tokenmeter.TokenMeter.guard()`（那才是现在唯一会拒绝的地方）。
    """

    __slots__ = ("_lock", "_reason", "_deadline", "_tokens_used",
                 "_cancelled_flag", "_spawned", "_set_at", "_expires_at",
                 "_expires_at_wall", "_expired_at", "_expire_why", "_expire_by",
                 "_last_reason", "_last_expires_at_wall", "_scoped")

    def __init__(self, *, deadline: float | None = None) -> None:
        self._lock = threading.Lock()
        self._reason: CancelReason | None = None
        self._deadline = deadline
        self._tokens_used = 0
        self._cancelled_flag = False
        #: 本 token 名下正在跑的子进程（`(进程, 台账号)`）。`cancel()` 会主动杀掉
        #: 它们 —— 一个跑 600 秒的 Lean 检查不会自己发现"有人按了停止"。
        self._spawned: list[tuple[Any, str]] = []
        #: 全局取消的读数三格：置位时刻 / 到期时刻 / 是否已失效（用户判据 g）。
        self._set_at = ""
        self._expires_at: float | None = None
        self._expires_at_wall = ""
        self._expired_at = ""
        self._expire_why = ""
        self._expire_by = ""
        #: 失效之后保留上一段的理由（读数用；判定只看 `_reason` 与 `_cancelled_flag`）。
        self._last_reason: CancelReason | None = None
        self._last_expires_at_wall = ""
        #: 作用域取消（S4 子树停，2026-11-28）：`{scope_task_id: episode}`。
        #: 它与全局 `_cancelled_flag` 是两个作用面：子树停只让那一支的派活/循环
        #: 读到取消，不许把"只管一支"的开关变成"全树永久焊死"。
        self._scoped: dict[str, dict[str, Any]] = {}

    # ------------------------------------------------- 子进程出生表
    def _episode_active_locked(self, ep: Mapping[str, Any]) -> bool:
        """一条作用域取消是否还在生效（未释放、未到点）。"""
        if str(ep.get("released_at") or ""):
            return False
        expires_at = ep.get("expires_at")
        if expires_at is not None and time.monotonic() >= float(expires_at):
            if not str(ep.get("expired_at") or ""):
                ep["expired_at"] = _wall_now()
                ep["expire_why"] = (f"drain 窗口到期（expires_at="
                                    f"{ep.get('expires_at_wall') or '?'}）")
            return False
        return True

    def _is_cancelled_locked(self) -> bool:
        """持锁状态下的三态取消判定（`cancelled` 与登记子进程共用这一处）。

        为什么要单独一个"持锁版"：`_register_spawned` 已经在锁里，
        而 `cancelled` 自己会再抢一次同一把非重入锁 ⇒ 直接调它会死锁
        （`deadline` 到点时 `run_cancellable` 会永久卡住）。
        所以两处都走这一个判据，条件只写一遍。

        `expires_at`（drain 窗口）到点 ⇒ 自动失效，并在读数里留"已到点失效"。
        这就是"停止发起新活"与"永久禁止派活"的分界：窗口结束之后，
        同一趟里后续的派活/循环不再被这条信号挡住（用户判据 b）。
        """
        if self._cancelled_flag:
            if self._expires_at is not None and time.monotonic() >= self._expires_at:
                self._expire_locked(
                    f"drain 窗口到期（expires_at={self._expires_at_wall or '?'}）")
                return False
            return True
        if self._deadline is not None and time.monotonic() >= self._deadline:
            return True
        return False

    def _expire_locked(self, why: str, *, by: str = "") -> None:
        """把全局取消置成"已失效"（保留上一段理由，只做读数）。

        只允许两处调用：① `expires_at` 到点的惰性路径；② 显式
        `release(scope_task_id="")`（停机开关已被撤走）。判据本身仍是
        `_is_cancelled_locked` 一处，这里只改状态、不做判断。
        """
        self._last_reason = self._reason
        self._last_expires_at_wall = self._expires_at_wall
        self._expired_at = _wall_now()
        self._expire_why = str(why or "取消信号已失效")
        self._expire_by = str(by or "")
        self._cancelled_flag = False
        self._reason = None
        self._expires_at = None
        self._expires_at_wall = ""

    def _reason_for_locked(self, task_id: str = "", *,
                           inside: "Callable[[str, str], bool] | None" = None
                           ) -> CancelReason | None:
        """当前生效的取消理由：全局优先，其次第一条命中的作用域取消。"""
        if self._is_cancelled_locked():
            if self._reason is not None:
                return self._reason
            if self._deadline is not None and time.monotonic() >= self._deadline:
                return CancelReason(
                    "deadline",
                    f"墙钟截止已到（deadline={self._deadline:.3f}，单调时钟）",
                    outcome_known=False, by="deadline",
                )
            return None
        want = str(task_id or "")
        for ep in self._scoped.values():
            if not self._episode_active_locked(ep):
                continue
            scope = str(ep.get("scope") or "")
            hit = bool(want) and (want == scope)
            fn = inside if inside is not None else ep.get("inside")
            if not hit and want and callable(fn):
                try:
                    hit = bool(fn(scope, want))
                except Exception:  # noqa: BLE001 —— 判不了就不算这一支命中
                    hit = False
            if hit:
                return ep.get("reason")
        return None

    def _cancelled_for_locked(self, task_id: str, *,
                              inside: "Callable[[str, str], bool] | None" = None
                              ) -> bool:
        if self._is_cancelled_locked():
            return True
        want = str(task_id or "")
        if not want:
            return False
        for ep in self._scoped.values():
            if not self._episode_active_locked(ep):
                continue
            scope = str(ep.get("scope") or "")
            if want == scope:
                return True
            fn = inside if inside is not None else ep.get("inside")
            if callable(fn):
                try:
                    if fn(scope, want):
                        return True
                except Exception:  # noqa: BLE001 —— 判不了就不算命中
                    continue
        return False

    def _register_spawned(self, proc: Any, task_id: str = "") -> None:
        with self._lock:
            # 守卫必须与 `cancelled`/`cancelled_for` 逐条一致：只判全局
            # `_cancelled_flag` 会漏掉 `deadline` 与作用域取消两条惰性路径，
            # 于是新起的子进程照样被登记进表、没有人会去杀它。
            if self._cancelled_for_locked(str(task_id or "")):
                # 取消与起进程的竞态：已经取消了就别留下一个没人管的进程。
                _kill(proc)
                return
            self._spawned.append((proc, str(task_id or "")))

    def _unregister_spawned(self, proc: Any) -> None:
        with self._lock:
            for i, (p, _tid) in enumerate(self._spawned):
                if p is proc:
                    del self._spawned[i]
                    return
            # 已经被 `cancel()` 从表里摘掉了（它清空整张表）—— 这正是
            # "取消与收尾同时发生"的形态，摘不到是期望的结果，不是错误。
            # 唯一不能做的是因此抛出去：那会让一次正常的收尾看起来像失败。

    def _kill_spawned(self, *, scope: str = "",
                      inside: "Callable[[str, str], bool] | None" = None) -> int:
        """杀掉本 token 名下在跑的子进程，返回杀掉的个数。

        `scope` 为空 ⇒ 全杀（全局取消）；给了子树根 ⇒ 只杀那一支里的
        （子树停不许把别的支的 Lean 检查也杀掉）。
        """
        want = str(scope or "")
        with self._lock:
            keep: list[tuple[Any, str]] = []
            kill: list[Any] = []
            for proc, tid in self._spawned:
                hit = True
                if want:
                    hit = (str(tid) == want)
                    if not hit and callable(inside):
                        try:
                            hit = bool(inside(want, str(tid)))
                        except Exception:  # noqa: BLE001
                            hit = False
                (kill if hit else keep).append(proc if hit else (proc, tid))
            self._spawned = keep
        for p in kill:
            _kill(p)
        return len(kill)

    @property
    def spawned_count(self) -> int:
        """当前在跑的子进程数（`0` = 没有）。诊断/报告用，不是判据。"""
        with self._lock:
            return len(self._spawned)

    # ---------------------------------------------------------------- 构造
    @classmethod
    def with_deadline(cls, seconds: float, **kw) -> "CancelToken":
        """在 `seconds` 秒后自动取消（单调时钟）。"""
        if seconds is None or seconds <= 0:
            raise ValueError(f"with_deadline 的秒数必须为正，收到 {seconds!r}")
        return cls(deadline=time.monotonic() + float(seconds), **kw)

    # ---------------------------------------------------------------- 状态
    @property
    def cancelled(self) -> bool:
        """是否已取消。到点的 deadline 也算取消（不需要谁来按按钮）。"""
        with self._lock:
            return self._is_cancelled_locked()

    @property
    def reason(self) -> CancelReason | None:
        """取消的理由；没取消时是 `None`（不是空串，也不是"默认理由"）。

        deadline 到点时的理由在这里才生成（惰性），因为可能没有线程
        去"通知"它 —— 这不是缺陷：`deadline` 的性质就是"没人按按钮它也会到"。
        `expires_at` 到点（drain 窗口结束）之后 `reason` 回到 None：这是
        "取消已失效"，不是"从来没取消过"（后者由 `cancel_state()` 的
        `expired/expired_at` 分开报）。
        """
        with self._lock:
            if self._is_cancelled_locked() and self._reason is not None:
                return self._reason
            if self._deadline is not None and time.monotonic() >= self._deadline:
                return CancelReason(
                    "deadline",
                    f"墙钟截止已到（deadline={self._deadline:.3f}，单调时钟）",
                    outcome_known=False,
                    by="deadline",
                )
            return None

    def cancelled_for(self, task_id: str, *,
                      inside: "Callable[[str, str], bool] | None" = None) -> bool:
        """这一趟（台账号 `task_id`）是不是在被取消的作用面里。

        全局取消 ⇒ 谁都算；子树取消 ⇒ 只有那一支里的算（`inside(scope, tid)`
        由调用方给，见 `Conductor.inside_subtree`）。这就是"置位与判停用同一个
        作用域"的唯一判据：`stop(root_task_id=X)` 不再把全局 token 置位。
        """
        with self._lock:
            return self._cancelled_for_locked(str(task_id or ""), inside=inside)

    def reason_for(self, task_id: str, *,
                   inside: "Callable[[str, str], bool] | None" = None
                   ) -> CancelReason | None:
        """这一趟命中的那条取消理由（作用域感知；没有 ⇒ None）。"""
        with self._lock:
            return self._reason_for_locked(str(task_id or ""), inside=inside)

    def cancel_state(self, scope_task_id: str = "") -> dict[str, Any]:
        """取消信号的读数（用户判据 g）：置位时刻 / 到期时刻 / 是否已失效。

        它只读不判：判定仍是 `cancelled` / `cancelled_for`。`scoped` 是
        作用域取消逐条读数（子树停的那一支、谁在何时置位、窗口多长、释放了没有）。
        """
        want = str(scope_task_id or "")
        with self._lock:
            live = self._is_cancelled_locked()
            reason = self._reason if live else self._last_reason
            out: dict[str, Any] = {
                "cancelled": bool(live),
                "set_at": self._set_at,
                "expires_at": self._expires_at_wall,
                "expired": bool((not live) and (self._expired_at
                                                or self._last_expires_at_wall)),
                "expired_at": self._expired_at,
                "expire_why": self._expire_why,
                "expire_by": self._expire_by,
                "reason": reason.to_dict() if reason is not None else None,
                "scoped": [],
            }
            if out["expired"] and not out["expired_at"]:
                out["expired_at"] = self._expired_at or self._last_expires_at_wall
            for scope, ep in self._scoped.items():
                if want and scope != want:
                    continue
                active = self._episode_active_locked(ep)
                scoped_reason = ep.get("reason")
                out["scoped"].append({
                    "scope": scope,
                    "cancelled": bool(active),
                    "set_at": str(ep.get("set_at") or ""),
                    "expires_at": str(ep.get("expires_at_wall") or ""),
                    "expired": bool(ep.get("expired_at")),
                    "expired_at": str(ep.get("expired_at") or ""),
                    "expire_why": str(ep.get("expire_why") or ""),
                    "released_at": str(ep.get("released_at") or ""),
                    "released_by": str(ep.get("released_by") or ""),
                    "released_why": str(ep.get("released_why") or ""),
                    "reason": (scoped_reason.to_dict()
                               if isinstance(scoped_reason, CancelReason) else None),
                })
            out["scoped"].sort(key=lambda x: str(x.get("scope") or ""))
            if want:
                hit = [e for e in out["scoped"] if e["scope"] == want]
                out["for_scope"] = hit[0] if hit else None
            return out

    def release_scope(self, scope_task_id: str, *, by: str = "",
                      why: str = "") -> dict[str, Any]:
        """显式终点（用户判据 a 的"停机文件 removed"半）：释放一条作用域取消。

        留痕三格：谁释放、何时、为什么。重复释放不改第一次的留痕（first-wins）。
        """
        scope = str(scope_task_id or "")
        with self._lock:
            ep = self._scoped.get(scope)
            if ep is None:
                return {"checked": False, "scope": scope,
                        "reason": f"没有 {scope!r} 这条作用域取消"}
            if not str(ep.get("released_at") or ""):
                ep["released_at"] = _wall_now()
                ep["released_by"] = str(by or "")
                ep["released_why"] = str(why or "显式释放")
            return {"checked": True, "scope": scope,
                    "released": True,
                    "released_at": ep.get("released_at"),
                    "released_by": ep.get("released_by"),
                    "released_why": ep.get("released_why")}

    def release(self, scope_task_id: str = "", *, by: str = "",
                why: str = "") -> dict[str, Any]:
        """释放取消：给了 `scope_task_id` ⇒ 只释放那一支；空 ⇒ 全局失效。

        全局这一档只用于"停机开关已被撤走"（`expires_at` 是另一条到点路径）。
        """
        scope = str(scope_task_id or "")
        if scope:
            return self.release_scope(scope, by=by, why=why)
        with self._lock:
            if not self._cancelled_flag and not self._expired_at:
                return {"checked": False, "scope": "",
                        "reason": "没有生效中的全局取消信号"}
            self._expire_locked(why or "显式释放", by=by)
            return {"checked": True, "scope": "",
                    "released": True,
                    "expired_at": self._expired_at,
                    "released_by": self._expire_by,
                    "released_why": self._expire_why}

    @property
    def tokens_used(self) -> int:
        """这一趟花了多少 token —— 读数，不再是判据。"""
        with self._lock:
            return self._tokens_used

    # ---------------------------------------------------------------- 动作
    def cancel(self, reason: str = "user", *, detail: str = "", by: str = "unknown",
               ttl_sec: float | None = None) -> CancelReason:
        """取消。幂等且 first-wins：第二次调用不改变第一次的理由。

        `ttl_sec`（2026-11-28，用户判据 a/b）：这一条取消的 drain 窗口。
        给了正数 ⇒ 到点自动失效（`cancelled` 变回 False，读数里写
        "已到点失效"）；`None` ⇒ 老行为（硬取消，永久生效，如 dispose）。
        窗口的语义是"停止发起新活"，不是"永久禁止一切派活"。

        为什么 reason 也不能改：它会被写进台账的 `detail`，而
        "为什么停的"必须只有一个答案 —— 两个答案等于没有答案。
        （`Task.validate` 的"终态先到先得"防的是同一件事的另一面：
        先写下的 `ended_at` 决定了这一行说什么，后来的取消只能什么都不做。）

        返回第一次定下的那个理由（而不是 None）：调用方拿它去写台账，
        于是"是谁先喊的停"是可审计的。

        ## 取消同时杀掉本 token 名下的子进程

        在锁内先收集、在锁外杀（`kill` 是系统调用，持锁做它会拖住所有读
        `cancelled` 的线程）。取消位只在第一次调用时置，但子进程表每次都清：
        第二次取消时若又起了新进程，那一个也该被杀（"先到先得"管的是 reason，
        不是"以后新起的进程就没人管了"）。

        ## `reason` 由 `CancelReason` 校一次受控词表

        这里不另写一份 `if reason not in CANCEL_CODES` —— 判断只在
        `CancelReason.__post_init__` 一处（同一件事两个落位是本项目反复踩的形态）。
        于是词表外的 code 会在这里以 `ValueError` 结束，而不会留下一个
        半取消的状态：`CancelReason` 构造失败发生在 `self._reason` 赋值之前，
        `_cancelled_flag` 也没被置位。

        为什么这条校验是必要的而不是多余的：`_signal_stop` 那一层的守卫只覆盖
        编排层入口，而 `cancel()` 本身是公开 API —— 任何调用方都能传编外的 code，
        它会原样写进台账的 `detail`。
        """
        with self._lock:
            if self._reason is None:
                # 先写理由，再置 flag。反过来会让"由 deadline/预算路径先看到
                # flag 为 True"的线程读到一个 `_reason is None` 的中间态，
                # 于是 `detail_of(None)` 把"预算耗尽"写成"未给出理由" ——
                # 一条内容错误但看起来正常的台账。锁保护的是读的原子性，
                # 而写入顺序保护的是状态的中间态不存在。
                self._reason = CancelReason(
                    code=reason, detail=detail, outcome_known=False, by=by
                )
                self._cancelled_flag = True
                self._set_at = _wall_now()
                self._expired_at = ""
                self._expire_why = ""
                self._expire_by = ""
                if ttl_sec is not None:
                    ttl = max(0.0, float(ttl_sec))
                    self._expires_at = time.monotonic() + ttl
                    self._expires_at_wall = _wall_at(ttl)
                else:
                    self._expires_at = None
                    self._expires_at_wall = ""
            reason_obj = self._reason
        # 杀子进程这一步走 `_kill_spawned`（"持锁取表 → 清表 → 锁外逐个杀"的唯一实现）。
        # 不要在这里再内联一份；那个公开方法 `cancel_children()` 已经退场。
        # 注意顺序：`_kill_spawned` 自己会抢同一把非重入锁，所以必须等上面那个 `with` 退出。
        self._kill_spawned()
        return reason_obj

    def cancel_scope(self, scope_task_id: str, reason: str = "user", *,
                     detail: str = "", by: str = "unknown",
                     ttl_sec: float | None = None,
                     inside: "Callable[[str, str], bool] | None" = None
                     ) -> CancelReason:
        """只取消 `scope_task_id` 那一支（S4 子树停，2026-11-28）。

        与 :meth:`cancel` 的差别是作用面，不是强度：全局 `cancelled` 不变，
        只有 `cancelled_for(那一支里的台账号)` 为真。这样 `conductor.stop(root_task_id=X)`
        不会把"只管一支"的开关变成"全树焊死"（真机 ode-cdc 14:21:23 的根因）。
        `inside(scope, task_id)` 由调用方提供（`Conductor.inside_subtree` 的布尔投影）；
        没给 ⇒ 只认台账号恰好等于子树根的那一趟（保守，不猜）。
        `ttl_sec` 与 `cancel()` 同义：drain 窗口到点自动失效；`None` ⇒ 永久。
        """
        scope = str(scope_task_id or "")
        if not scope:
            return self.cancel(reason, detail=detail, by=by, ttl_sec=ttl_sec)
        with self._lock:
            ep = self._scoped.get(scope)
            if ep is None:
                ep = {
                    "scope": scope,
                    "reason": CancelReason(code=reason, detail=detail,
                                           outcome_known=False, by=by),
                    "set_at": _wall_now(),
                    "expires_at": None,
                    "expires_at_wall": "",
                    "expired_at": "",
                    "expire_why": "",
                    "released_at": "",
                    "released_by": "",
                    "released_why": "",
                    "inside": inside,
                }
                if ttl_sec is not None:
                    ttl = max(0.0, float(ttl_sec))
                    ep["expires_at"] = time.monotonic() + ttl
                    ep["expires_at_wall"] = _wall_at(ttl)
                self._scoped[scope] = ep
            reason_obj = ep["reason"]
        self._kill_spawned(scope=scope, inside=inside)
        return reason_obj

    def consume_tokens(self, n: int) -> int:
        """记一笔 token 消耗，返回累计值（读数，不是判据）。

        这个方法的语义是记账，不是判据：它不返回 bool、也不在超预算时把
        `cancelled` 置起来 —— 那会是一条强杀路径。现在它只记账：
        "这一趟花了多少"必须看得见，但花多少都不会让这一趟停。

        为什么仍然返回一个数而不是 `None`：调用方就地能拿到累计值
        （写成 `None` 的话，想看这个数的人得再抢一次锁读属性），
        而且"返回一个数"本身就把"这里不再说停"写在了签名上。
        """
        with self._lock:
            self._tokens_used += max(0, int(n))
            return self._tokens_used

    def raise_if_cancelled(self) -> None:
        """在 handler 的关键点调用它 —— 协作式取消的全部实现。

        为什么不做抢占式（`threading.Thread.kill` 之类）：本项目不自己 spawn
        进程/线程去跑角色（那会让离线、确定性、可复现全部失守，设计 §1.3）。
        更实际的理由是：在事务中间强杀会让"已写了半张表"成为常态，
        而半张表比"慢一点"危险得多。所以取消是请求，执行单元在
        它能安全停下的点上响应。

         子进程是这条纪律的例外：一个跑 600 秒的 Lean 检查
        "能在安全停下的点上响应"这件事不成立 —— 它根本没有那样的点。
        所以由 `cancel()` 主动杀（`_kill_spawned`），而不是等它自己发现。
        杀子进程不破坏上面那条理由：子进程不写我们的表，它写的是自己的工作目录。
        """
        with self._lock:
            # 判据与理由在同一次持锁里取（判据即 `_is_cancelled_locked` 那两条）。
            reason = self._reason_for_locked()
        if reason is None:
            return
        raise CancelRequested(detail_of(reason) if reason else "cancelled")

    def raise_if_cancelled_for(self, task_id: str, *,
                               inside: "Callable[[str, str], bool] | None" = None
                               ) -> None:
        """作用域感知版 `raise_if_cancelled`：这一趟不在被取消的那一支里就不抛。"""
        with self._lock:
            if not self._cancelled_for_locked(str(task_id or ""), inside=inside):
                return
            reason = self._reason_for_locked(str(task_id or ""), inside=inside)
        raise CancelRequested(detail_of(reason) if reason else "cancelled")

    def to_dict(self) -> dict:
        """台账/日志形态。`reason` 为 None 时原样是 None（不折叠成默认理由）。

        `tokens_used` 是唯一与取消同处一处的读数；它不参与判定。
        `cancel_state` 是用户判据 g 要的那三格（置位/到期/已失效），
        外加作用域取消逐条读数。
        """
        r = self.reason
        return {
            "cancelled": self.cancelled,
            "reason": r.to_dict() if r is not None else None,
            "tokens_used": self.tokens_used,
            "cancel_state": self.cancel_state(),
        }


def detail_of(reason: CancelReason | None) -> str:
    """把理由渲染成人可读的一句话。None ⇒ 明确写"未给出理由"。

    这里不返回空串：空串在台账里与"这一列没填"长得一样，
    而"取消了但说不出为什么"是一件需要被看见的事。
    """
    if reason is None:
        return "取消（未给出理由）"
    return f"取消[{reason.code}] {reason.detail}".strip()


def _kill(proc: "subprocess.Popen") -> None:
    """尽力杀掉一个子进程；杀不掉不抛（真正的失败由调用方那一条报出来）。"""
    try:
        proc.kill()
    except Exception:  # noqa: BLE001 - 已经退出 / 句柄关了，都无所谓
        pass
