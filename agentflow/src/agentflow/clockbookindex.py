# -*- coding: utf-8 -*-
"""计时器簿记的索引面：堆、热集、到点读法、周期记录。

## 这个模块为什么存在

2026-11-20 业主「还有超800的？派人拆」⇒ `clock.py` 由底向上拆的第四刀。
`TimerBook`（615 行、33 个方法）与 `Timer`、`book()`、`target_state()` 构成一个
运行期成环的整体：`Timer.due_reason` 会在没给读数时问 `target_state`，`target_state`
问 `book`，`book` 造 `TimerBook`，`TimerBook` 存 `Timer` —— 四者必须同处一个模块，
否则任一方向的 import 都是环。所以这一刀不是搬顶层块，而是把 `TimerBook` 里
"只碰自己的索引/热集/到点读法"的那 24 个方法整体抽成混入类，让核心那一刀能落进 800 行内。

## 装了什么

`_BookIndexMixin`：`_heap_due` / `_rebuild_index` / `_ensure_index` / `_index_one` /
`_unindex_one` / `sync_index` / `waiters_of` / `waiters_count` / `pending_count` /
`total_count` / `heap_size` / `mark_hot` / `hot_count` / `pop_hot` / `clear_hot` /
`next_due_epoch` / `next_reconcile_epoch` / `next_wake_epoch` / `mark_reconciled` /
`reconcile_count` / `_periodics_quiet` / `needs_full_scan` / `can_early_exit` / `pop_due`。

以及盘身份面（2026-12-10 缺陷 D4 的修法，见下一节）：`disk_changed` / `_stamp_now` /
`_forget_loaded` / `_stamp_now_epoch` / `book_read_stamp` / `disk_reads`。

## 盘身份面为什么也在这里

D4 的现场：常驻的 web 进程按工作区缓存 `TimerBook`，而 `load()` 只在第一次读盘，
于是页面读到的是启动那一刻的快照（一条 20:12 就已 fired 的钟，21:24 的页面还写着
"它挂在时钟上等"）。修法是每次读之前比一下 `state.json` 的 `(mtime_ns, size)`：
变了重读，没变仍走内存。这一节是那次修的落点，放进混入类只为让 `clocktimer.py`
留在 800 行内（与 `MAX_TERMINAL_KEPT` 挪到这里的理由同形）—— 它碰的仍是
`TimerBook` 自己的状态：`_loaded` / `_timers` / `_periodics` / `load_error`。

以及 `Periodic`：周期记录（到点不消耗的那一类）。它只依赖词表、三态读数、
`due_message` 与 `purpose_of`，与 `TimerBook` 的索引面同属"簿记的数据面"，一起放在
`Timer` 之下，于是核心那一刀不再被它撑爆。

## 等价性证据

方法体逐字未改（`temp/split1_mixin.py` 逐方法 AST dump 比对：搬走的 24 个方法全等，
类里一个都没留下）；`TimerBook` 的公开方法面一个字没变（继承之后 `dir()` 相同），
所以 `from .clock import TimerBook` 的调用点与判据不用改。
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from .clockbase import (  # noqa: F401 — 这些名字由 clockbase 定义
    PERIODIC_STATES,
    TARGET_STATES,
    ClockError,
    ClockStateError,
    Reading,
    _parse_iso,
)
from .clockrun import (  # noqa: F401 — 这些名字由 clockrun 定义
    due_message,
    now,
    purpose_of,
)

from .clockbase import ClockError
from .clockbase import RECONCILE_EVERY_SEC
from .clockbase import Reading
from .clockbase import UTC
from .clockbase import _iso
from .clockbase import _parse_iso
from datetime import datetime
import heapq


class _BookIndexMixin:
    """TimerBook 的混入：见模块头。方法体逐字未改。"""

    @staticmethod
    def _heap_due(timer: Timer) -> float | None:
        """这一条计时器"下一次该被叫醒"的墙钟纪元；`None` = 它不进堆。

        两半取较早者：

        1. 钟点那一半：`due_epoch`（起表时就落盘的那一格）；老行没有它就按 `due_at`
           现解析。两条都读不出来 => 这一条不进堆（三态：判不了就交给补偿对账，
           不许折成"没有到点"）。
        2. 等谁的上限那一半：`created_at + max_wait_sec`（`cap_passed` 判的就是这一格）。
           纯等待（没有上限）两半都没有 => 不进堆。
        """
        if timer.state != "pending":
            return None
        stamps: list[float] = []
        if timer.due_epoch is not None:
            try:
                stamps.append(float(timer.due_epoch))
            except (TypeError, ValueError):
                # 盘上这一格坏掉（手改过 / 老写入方写了字符串）：不当成"没有到点"，
                # 退到下面按 `due_at` 现解析；两条都读不出来才不进堆（交给补偿对账判）。
                pass
        else:
            due = timer.due_datetime()
            if due is not None:
                stamps.append(due.timestamp())
        if timer.max_wait_sec is not None:
            try:
                created = _parse_iso(timer.created_at).timestamp()
            except ClockError:
                created = None
            if created is not None:
                stamps.append(created + max(0.0, float(timer.max_wait_sec)))
        return min(stamps) if stamps else None


    def _rebuild_index(self) -> None:
        """按 `state.json` 的行序重建派生索引（`load` 时一次；判据可随时重放）。"""
        self._waiters = {}
        self._heap = []
        self._seq_of = {}
        self._in_heap = set()
        self._pending = set()
        self._hot = set()
        self._order_seq = 0
        order = sorted(self._timers.values(), key=lambda t: (t.due_at, t.timer_id))
        for timer in order:
            self._order_seq += 1
            self._seq_of[timer.timer_id] = self._order_seq
            if timer.state == "pending":
                self._index_one(timer)
        self._index_ready = True


    def _ensure_index(self) -> None:
        if not self._index_ready:
            self._rebuild_index()


    def _index_one(self, timer: Timer) -> None:
        """把一条 pending 计时器登记进反查索引与堆（重复调用不会重复入堆）。"""
        if timer.state != "pending":
            return
        self._pending.add(timer.timer_id)
        key = _target_key(timer)
        if key:
            self._waiters.setdefault(key, set()).add(timer.timer_id)
        due = self._heap_due(timer)
        if due is not None and timer.timer_id not in self._in_heap:
            heapq.heappush(self._heap,
                           (due, self._seq_of.get(timer.timer_id, 0), timer.timer_id))
            self._in_heap.add(timer.timer_id)


    def _unindex_one(self, timer: Timer) -> None:
        """把它从反查索引里摘掉；堆里那一条留给惰性删除（到点时刻不会变）。"""
        self._pending.discard(timer.timer_id)
        self._hot.discard(timer.timer_id)
        key = _target_key(timer)
        if key:
            peers = self._waiters.get(key)
            if peers is not None:
                peers.discard(timer.timer_id)
                if not peers:
                    self._waiters.pop(key, None)
        self._in_heap.discard(timer.timer_id)


    def sync_index(self, timer: Timer) -> None:
        """一条计时器的状态可能变了 —— 把派生索引与它对上（幂等，O(log N)）。

        调用点只有四个：`add`（新起一条）、`cancel`（转取消态）、到点动作成功之后
        （转 fired）、`load`（重建）。漏掉任何一处，`waiters_by_target` 或堆就会与
        台账分家 —— 两条差分判据（堆 == 线性扫 / 索引 == 全表扫）就是钉子。
        """
        self._ensure_index()
        if timer.timer_id not in self._seq_of:
            self._order_seq += 1
            self._seq_of[timer.timer_id] = self._order_seq
        self._unindex_one(timer)
        self._index_one(timer)


    def waiters_of(self, target_key: str) -> list[Timer]:
        """等这个对象的那几条（O(1) 反查；返回的是快照，调用方可以边遍历边改状态）。"""
        self._ensure_index()
        ids = self._waiters.get(str(target_key or ""))
        if not ids:
            return []
        out: list[Timer] = []
        for tid in ids:
            timer = self._timers.get(tid)
            if timer is not None and timer.state == "pending":
                out.append(timer)
        out.sort(key=lambda t: self._seq_of.get(t.timer_id, 0))
        return out


    def waiters_count(self) -> int:
        """被索引的"等谁"关系有多少条（读数用，不是判据）。"""
        self._ensure_index()
        return sum(len(ids) for ids in self._waiters.values())


    def pending_count(self) -> int:
        """还 pending 的条数（O(1)）。"""
        self._ensure_index()
        return len(self._pending)


    def total_count(self) -> int:
        """台账里的总行数（O(1)；改前的 `pending()` 会把它们全部排序一遍）。"""
        return len(self._timers)


    def heap_size(self) -> int:
        self._ensure_index()
        return len(self._in_heap)


    def mark_hot(self, timer: Timer) -> None:
        """记下"已经判成到点、只等下一次投递"的那一条（事件消账的产物）。

        为什么不在此刻直接投递：投递要写 mailbox 行与唤醒标记，而事件常常发生在另一
        步的中间（子代理落定、程序收口）。当场写会让"本步刚派出去的子代理已经回来了"
        变成一次抢占 —— `agent_loop._wait_for_children` 读到时钟唤醒就提前返场，于是
        每一次扇出都多花一个模型回合。那是拿钱换来的"零时延"，方向反了（实测：
        `tests/test_agent_loop.py::test_a_role_can_fan_out_a_batch_in_one_step` 在
        当场投递的版本下 ok_count 从 2 掉到 1，第二次派的活没在这一步回来）。

        判据要的是"不用等下一拍扫表"：这一格就是那个落点 —— 下一拍只按热表投那几条，
        O(k)，不扫全表。
        """
        self._hot.add(timer.timer_id)


    def hot_count(self) -> int:
        return len(self._hot)


    def pop_hot(self) -> list[Timer]:
        """取出热表里的那几条（按台账序；不在这里判到点 —— 判据仍然只有 `due_reason`）。"""
        self._ensure_index()
        ids = sorted(self._hot, key=lambda t: self._seq_of.get(t, 0))
        self._hot.clear()
        out: list[Timer] = []
        for tid in ids:
            timer = self._timers.get(tid)
            if timer is not None and timer.state == "pending":
                out.append(timer)
        return out


    def clear_hot(self) -> None:
        """全表对账之后热表就空了（对账已经把每一条都判过一遍）。"""
        self._hot.clear()


    def next_due_epoch(self) -> float | None:
        """堆顶那一条的到点时刻（O(1) peek；惰性删掉已经不作数的堆顶）。

        `None` 有两种情形（都不许折成"到点是 0"）：堆里一条都没有（全部是纯等待或
        已经空了），或者读不成 —— 后者由 `load_error` 与 `can_early_exit` 分开报。
        """
        self._ensure_index()
        while self._heap:
            due, _seq, tid = self._heap[0]
            timer = self._timers.get(tid)
            if timer is None or timer.state != "pending" or tid not in self._in_heap:
                heapq.heappop(self._heap)
                self._in_heap.discard(tid)
                continue
            return due
        return None


    def next_reconcile_epoch(self) -> float | None:
        """下一次补偿对账应当发生的时刻；还没对账过 => `None`（第一拍必全扫）。"""
        if self._last_reconcile_at is None:
            return None
        return self._last_reconcile_at + RECONCILE_EVERY_SEC


    def next_wake_epoch(self) -> float | None:
        """下一次"必须醒过来看一眼"的时刻：堆顶 / 下次对账 / 周期性巡查的下一拍。

        口径写死在这里（`next_wake_in_sec` 与挂机片长的封顶都读它）：取三者的较早者。
        为什么把对账也放进来：对账是漏发事件的唯一兜底（见 `EVENT_CLOSE_HOOKS`），
        挂机的人若用一个长拍把对账时刻压过去，那条兜底就要再等一拍才跑。
        为什么把周期性巡查也放进来：它不在计时器的堆里（`Periodic` 是另一本账），
        漏了它就会出现"挂机把一个 20 分钟的巡查睡过去"。
        """
        self._ensure_index()
        cands: list[float] = []
        due = self.next_due_epoch()
        if due is not None:
            cands.append(due)
        rec = self.next_reconcile_epoch()
        if rec is not None:
            cands.append(rec)
        for periodic in self.running_periodics():
            nxt = periodic.next_datetime()
            if nxt is not None:
                cands.append(nxt.timestamp())
            if periodic.until_sec is not None:
                try:
                    created = _parse_iso(periodic.created_at).timestamp()
                except ClockError:
                    created = None
                if created is not None:
                    cands.append(created + max(0.0, float(periodic.until_sec)))
        return min(cands) if cands else None


    def mark_reconciled(self, reading: Reading) -> None:
        """记下"这一拍做了一次全表对账"（早退与 `next_wake_in_sec` 都读它）。"""
        if reading.wall is not None:
            self._last_reconcile_at = reading.wall.timestamp()
        if reading.monotonic is not None:
            self._last_scan_mono = reading.monotonic
        self._reconcile_count += 1


    def reconcile_count(self) -> int:
        """这个簿记一共对账过几次（读数用）。"""
        return self._reconcile_count


    def _periodics_quiet(self, now_epoch: float) -> bool:
        """周期性巡查这一半能不能被早退跳过（能跳 = 这一拍它一定什么都不做）。"""
        for periodic in self.running_periodics():
            if periodic.wait_for:
                # 它等谁 => 那一半要问 target_state，早退会把它压过去。
                return False
            nxt = periodic.next_datetime()
            if nxt is not None and now_epoch >= nxt.timestamp():
                return False
            if periodic.until_sec is not None:
                try:
                    created = _parse_iso(periodic.created_at).timestamp()
                except ClockError:
                    continue
                if now_epoch - created >= max(0.0, float(periodic.until_sec)):
                    return False
        return True


    def needs_full_scan(self, reading: Reading) -> tuple[bool, str]:
        """这一拍要不要"全表对账"（补偿扫描）。返回 `(要不要, 为什么要)`。

        三条要（一条都不许折成"不要"）：

        1. 簿记/时钟读不全：读不成 => 没查成，不许早退；
        2. 还没对过账（第一拍）：改前的行为就是第一拍全扫，这一档照旧；
        3. 到了 `RECONCILE_EVERY_SEC`（补偿对账：漏发事件的兜底），或者这一拍与
           上一次判定之间单调计数没走动。后半条是保守方向：时钟停住（或两拍落在同一刻）
           时"时间没动"意味着这一拍的输入只变了台账那一半，而台账可能被事件漏发、
           被别的进程改过 ⇒ 这一拍照旧全扫。真机上两个来源都按真实时间前进，这一条
           从不触发；它换来的是"时钟停住时最多退化成改前的全扫"，而不是"永久挂起"。
        """
        self._ensure_index()
        if self.load_error:
            return True, self.load_error
        if reading.status != "ok":
            return True, (f"时钟只有 {reading.status} 读数"
                          f"（{reading.reason or '两个来源没有都读到'}）=> 判不了，照旧全扫")
        if reading.wall is None or reading.monotonic is None:
            return True, "墙钟或单调计数读不到 => 判不了，照旧全扫"
        if self._last_reconcile_at is None or self._last_scan_mono is None:
            return True, "这一份簿记还没对过账 => 第一拍照旧全扫"
        if reading.monotonic <= self._last_scan_mono:
            return True, ("这一拍与上一次判定之间单调计数没有走动 => 台账那一半可能变了，"
                          "照旧对账（时钟停住时不许早退）")
        if reading.wall.timestamp() >= self._last_reconcile_at + RECONCILE_EVERY_SEC:
            return True, f"补偿对账到点（每 {RECONCILE_EVERY_SEC:g} 秒一次）"
        return False, ""


    def can_early_exit(self, reading: Reading) -> tuple[bool, str]:
        """这一拍能不能"查过了、没有到点的"就收工（不扫表、不问 target_state）。

        前提是 `needs_full_scan` 已经说"不用对账"；这里只再问一句"现在还没到任何一件
        该醒的事"：`min(堆顶, 下次对账, 下一次周期性巡查)` 还没到，并且周期性巡查
        那一半确实无事可做（`_periodics_quiet`）。

        三态一条不少：这一档下不许有任何"没查成折成没有"的折叠 —— 读不成的情形全部在
        `needs_full_scan` 里被拦成"要全扫"了。
        """
        self._ensure_index()
        if self.load_error or reading.status != "ok" or reading.wall is None:
            return False, "读不全 => 不许早退（交给 needs_full_scan 判）"
        now_epoch = reading.wall.timestamp()
        nxt = self.next_wake_epoch()
        if nxt is None:
            return False, "簿记里既没有到点也没有对账时刻 => 判不了，照旧全扫"
        if now_epoch >= nxt:
            return False, f"下一个到点/对账时刻（{_iso(datetime.fromtimestamp(nxt, UTC))}）已经到了"
        if not self._periodics_quiet(now_epoch):
            return False, "有周期性巡查这一拍就该动了（或它等谁）=> 不能早退"
        return True, ""


    def pop_due(self, reading: Reading) -> list[Timer]:
        """堆里到点时刻已经过了的那些（按台账序；不真的弹出，投递之后由 `sync_index` 摘掉）。

        它是"到点判定"的候选集：调用方仍要逐条过 `due_reason`（那是唯一判据），
        于是"堆给的候选"与"线性扫"在判据上完全同源 —— 堆只决定"谁值得看一眼"。

        为什么不在这里就 `heappop`：候选未必真到点（`due_reason` 空），把没到点的那一条
        从堆里扔掉会让它到点之后再也冒不出来。留在堆里则最坏是"每拍多看它一眼"，
        代价 O(log N)，而丢掉的代价是永久挂起。
        """
        self._ensure_index()
        now_epoch = reading.wall.timestamp() if reading.wall is not None else None
        if now_epoch is None:
            # 空表在这里不是"没有到点"，是"判不了"：墙钟读不到就没法比"现在几点"。
            # 不抛也不编一个 0 —— 调用方（`fire_due`）在进这一支之前已经要求读过 `ok`，
            # 所以这一支只会出现在直接调它的读数路径上，空表就是"这一格没查成"。
            return []
        out: list[Timer] = []
        seen: set[str] = set()
        for due, _seq, tid in sorted(self._heap):
            if due > now_epoch:
                break
            if tid in seen:
                continue
            timer = self._timers.get(tid)
            if timer is None or timer.state != "pending" or tid not in self._in_heap:
                continue
            seen.add(tid)
            out.append(timer)
        out.sort(key=lambda t: self._seq_of.get(t.timer_id, 0))
        return out


    # ------------------------------------------------- 盘身份面（见模块头 D4）
    def _init_disk_stamp(self) -> None:
        """盘身份三格的初值（由 `TimerBook.__init__` 调一次）。

        - `_disk_stamp`：这一份簿记是从盘上哪一版读来的 `(mtime_ns, size)`；`None` = 还没读过；
        - `_read_at_epoch`：读盘那一刻（按取时口量；`None` = 还没读过）；
        - `_disk_reads`：这一份簿记真的读了几次盘（判据用它证明"盘没变时没重读"）。
        """
        self._disk_stamp: tuple[int, int] | None = None
        self._read_at_epoch: float | None = None
        self._disk_reads = 0

    def _ensure_loaded(self) -> None:
        """内部访问器的载入：没读过才读，读过就用内存这一版（不再 stat）。

        为什么内部访问器不比盘身份：一次 `fire_due` 会调好几个访问器（`all_periodics`
        实测 7 次），每次都 `stat()` 在 Windows 上合计约 1ms —— 而"早退的一拍必须比
        全扫快一个数量级"是既有判据（`test_the_clock_scales_with_the_book.py` 的 f 条）。
        比对留在读者入口（`require_loaded(check=True)` / `book(check=True)`）：一次读
        只 stat 一次，跨读一定重新比对。
        """
        if not self._loaded:
            self.load()

    def _prepare_load(self) -> bool:
        """`load()` 的第一段：盘变了就忘掉内存这一版并准备重读；没变就说"不用读了"。

        返回 `True` = 继续往下读盘；`False` = 盘没变、内存这一版还算数（`load` 直接返回）。

        为什么在混入类里：它碰的是 `TimerBook` 自己的状态，而 `clocktimer.py` 要留在
        800 行内（见模块头）。三条动作与它们的顺序就是修法本身：
        变了 ⇒ `_forget_loaded()`；没变且读过 ⇒ 直接复用；否则就是首次读。
        """
        # 上一次读盘失败（load_error 非空）时不能复用缓存：坏行可能已在盘上被
        # 修好而 (mtime_ns, size) 没变（原地改写/恢复时间戳/大小恰好相同），
        # 继续吃缓存会把一次可恢复的读失败永久钉成 ClockStateError，收工门的
        # programs 格就再也转不了绿。失败不缓存；盘没变也重试一次。
        if self.disk_changed() or self.load_error:
            self._forget_loaded()
        elif self._loaded:
            return False
        self._loaded = True
        self._disk_stamp = self._stamp_now()
        self._disk_reads += 1
        self._read_at_epoch = self._stamp_now_epoch()
        return True

    def require_loaded(self, *, check: bool = True) -> "TimerBook":
        """取到一份可用的簿记；`check=True` 先比盘身份（变了就重载）。

        `check=False` 只给写者自己那一拍的热路径（`clockfire.fire_due`）用：一次
        `stat()` 比早退那一整拍还贵。读者的入口一律用缺省的 `True` —— D4 的现场
        就是一个读者进程从不重新比对盘。
        """
        if check:
            self.load()
        else:
            self._ensure_loaded()
        if self.load_error:
            raise ClockStateError(self.load_error)
        return self

    def _stamp_now(self) -> tuple[int, int] | None:
        """盘上 `state.json` 的身份：`(mtime_ns, size)`；不在盘上（或 stat 不成）⇒ `None`。

        两个数一起取，是为了两头都不漏：

        - 只看 mtime，会在时间戳粒度粗的盘上漏掉"同一刻的两次写"；
        - 只看 size，会漏掉"同长度的改写"（例如把 `state` 从 `fired` 改成
          `waked` 这类同长替换，或只换一个同长的 `fired_at`）。

        文件不在与 stat 失败都返回 `None`：那是"这一版没有可比的盘"，不是错误。
        """
        try:
            info = self.state_path.stat()
        except OSError:
            return None
        return (int(info.st_mtime_ns), int(info.st_size))

    def disk_changed(self) -> bool:
        """盘上那一份还是不是内存里这一版（`True` = 该重读了）。

        没读过（`_loaded` 为假）一律 `False`：首次载入走 `load()` 自己的路径，
        这里只回答"已经读过的那一版还算不算数"。
        """
        return bool(self._loaded) and self._stamp_now() != self._disk_stamp

    def _forget_loaded(self) -> None:
        """把内存里那一版清掉（重读之前）：簿记、发号器、派生索引、读盘失败的理由。

        必须清干净：只重建 `_timers` 而不清 `_periodics` / `_next_seq`，会把上一版的
        周期巡查与发号器带进新一版 —— 那种残留没有任何地方会报错，只会让读数慢慢分家。
        """
        self._loaded = False
        self._timers = {}
        self._periodics = {}
        self._next_seq = 1
        self._terminal_dropped = 0
        self.load_error = ""
        self._disk_stamp = None
        self._read_at_epoch = None

    def _stamp_now_epoch(self) -> float | None:
        """记"这一份簿记是什么时候读进来的"（走取时口，与页面别的时刻同一个钟）。

        读不到墙钟 ⇒ `None`（不是 0）：0 会把"没读到"说成"1970 年读过一次"。
        """
        reading = now()
        return reading.wall.timestamp() if reading.wall is not None else None

    def book_read_stamp(self) -> dict[str, Any]:
        """这一份簿记的年龄读数：`{read_at, book_age_sec}`（页面显示"簿记 N 秒前"）。

        - `read_at`：这一份内存簿记从盘上读进来的那一刻（`""` = 还没读过）；
        - `book_age_sec`：到现在几秒（`None` = 还没读过，或现在读不到时钟）。

        两档缺口都是"没读到"，不许折成 0：0 会被读成"刚刚读过" —— 而 D4 的现场
        正是一次"看起来刚刚读过"的旧快照。年龄只按取时口量（不用进程墙钟），
        于是它与页面上的停滞秒数、等待秒数是同一个钟。
        """
        at = self._read_at_epoch
        if at is None:
            return {"read_at": "", "book_age_sec": None}
        stamp = _iso(datetime.fromtimestamp(float(at), UTC))
        reading = now()
        if reading.wall is None:
            return {"read_at": stamp, "book_age_sec": None}
        age = float(reading.wall.timestamp()) - float(at)
        return {"read_at": stamp, "book_age_sec": round(max(0.0, age), 3)}

    @property
    def disk_reads(self) -> int:
        """这一份簿记真的读了几次盘（判据用它证明"盘没变时没重读"）。"""
        return int(self._disk_reads)


@dataclass
class Periodic:
    """一条周期性巡查。M 的"巡视"就是这一类（等 20 分钟 + 周期性巡查）。

    与一次性计时器的区别只在"到点之后怎么走"：一次性到点即消耗，周期性到点不消耗、
    `next_at` 前移到下一拍、`fires` 递增，直到被 `periodic_stop` 停 / `until_sec` 到 /
    被等的那对象收口。三个终态都写进 `stopped_reason`（空 = 还在跑）。
    """

    periodic_id: str
    every_sec: float
    purpose: str
    to: str
    task_id: str
    role: str
    workspace: str
    created_at: str
    next_at: str
    state: str = "running"
    fires: int = 0
    last_fired_at: str = ""
    stopped_at: str = ""
    stopped_reason: str = ""
    until_sec: float | None = None
    wait_for: str = ""
    wait_for_resolved: str = ""
    wait_state: str = ""
    next_mono: float | None = None
    clock_token: str = ""

    def __post_init__(self) -> None:
        if self.state not in PERIODIC_STATES:
            raise ValueError(
                f"state 必须是 {PERIODIC_STATES} 之一，收到 {self.state!r}")
        if float(self.every_sec) <= 0:
            raise ValueError(f"every_sec 必须是正数，收到 {self.every_sec!r}")
        if self.wait_state and self.wait_state not in TARGET_STATES:
            raise ValueError(
                f"wait_state 必须是 {TARGET_STATES} 之一，收到 {self.wait_state!r}")

    @property
    def purpose_missing(self) -> bool:
        return not str(self.purpose or "").strip()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "Periodic":
        fields = set(cls.__dataclass_fields__)
        return cls(**{k: v for k, v in dict(raw).items() if k in fields})

    def next_datetime(self) -> datetime | None:
        try:
            return _parse_iso(self.next_at)
        except ClockError:
            return None

    def elapsed_sec(self, reading: Reading | None = None) -> float | None:
        """从起表到现在跑了多久（`until_sec` 那条闸按它判）。读不到 => None。"""
        got = reading if reading is not None else now()
        if got.status == "unknown" or got.wall is None:
            return None
        try:
            return max(0.0, (got.wall - _parse_iso(self.created_at)).total_seconds())
        except ClockError:
            return None

    def remaining_sec(self, reading: Reading | None = None) -> float | None:
        """离下一拍还有多少秒。读不到时钟 => None（不是 0）。"""
        got = reading if reading is not None else now()
        if self.state != "running":
            return 0.0
        if got.status == "unknown":
            return None
        nxt = self.next_datetime()
        if nxt is None or got.wall is None:
            return None
        return max(0.0, (nxt - got.wall).total_seconds())

    def last_message(self, reading: Reading | None = None) -> str:
        """上一次报醒那句话（周期性巡查的定死格式；目的走唯一取值口）。"""
        return due_message(purpose=purpose_of(self), waited_sec=None,
                           created_at=None, fired_at=None,
                           every_sec=self.every_sec, fires=self.fires)

    def row(self, reading: Reading | None = None) -> dict[str, Any]:
        """给工具面/判据读的一行。业主点名的六格都在最前面。"""
        got = reading if reading is not None else now()
        return {
            "periodic_id": self.periodic_id,
            "every_sec": self.every_sec,
            "purpose": self.purpose,
            "fires": int(self.fires),
            "next_at": self.next_at,
            "stopped_reason": self.stopped_reason,
            "purpose_missing": self.purpose_missing,
            "state": self.state,
            "to": self.to,
            "task_id": self.task_id,
            "role": self.role,
            "created_at": self.created_at,
            "last_fired_at": self.last_fired_at,
            "remaining_sec": self.remaining_sec(got),
            "until_sec": self.until_sec,
            "wait_for": self.wait_for,
            "wait_for_resolved": self.wait_for_resolved,
            "wait_state": self.wait_state,
            "stopped_at": self.stopped_at,
            "last_message": self.last_message(got) if self.fires else "",
        }


def _target_key(timer: Timer) -> str:
    """"等谁"的读口键：解析后的对象优先（起表时查过一次，不必每次重解析）。"""
    return timer.wait_for_resolved or timer.wait_for


#: `state.json` 里最多留多少条终态计时器（fired / cancelled）。
#:
#: 为什么要有上限（真机 2026-10-28，projects/paper-rewrite-78，3 小时那一趟）：
#: 50 分钟时 state.json 158 KB / 82 条（终态 72 = 88%），110 分钟 350 KB / 172 条；
#: 斜率 1.6 KB/分钟 ⇒ 10 小时约 1 MB、24 小时约 2.4 MB。而 `save()` 每次都整份重写，
#: 于是写放大随运行时长线性上升 —— 而这套东西的常态就是小时级、多子代理地跑。
#: 终态条目只是历史（不进堆、不参与到点判定、不再被任何判据读），所以可以压。
#: 200 条的取舍：一次 `conductor.patrol` 的读数窗口通常只看最近几十条；
#: 而清掉多少条会记进 `dropped_terminal`（读数，不许静默丢）。
MAX_TERMINAL_KEPT: int = 200
