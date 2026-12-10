# -*- coding: utf-8 -*-
"""缺陷 D4：常驻的读者不许一辈子用启动那一刻的计时器簿记。

## 现场（取证在 `temp/b4-waiting/REPORT.md`，本文件不重查）

一个 20:11:57 起来的 web 进程，到 21:24:42 还在 `/api/roster` 上把 B4 写成
`state=standby`、理由「它挂在时钟上等（tm-000066）」；而盘上 `tm-000066` 早在
20:12:10.367 就 `state=fired` 了。根因：`clocktimer.book()` 按工作区缓存 `_BOOKS`，
`TimerBook.load()` 只在第一次读盘 ⇒ 那个进程的簿记是「启动那一刻的快照」。
重启之后同一行立刻变回 `silent`。

## 修法（本文件判的就是这三件事）

1. `require_loaded()` / `book()` 每次读之前比一下 `state.json` 的 `(mtime_ns, size)`：
   变了就重读，没变仍走内存（每读一次多一趟 `stat`，不是重读全文）；
2. 基于簿记的页面读数带 `read_at` / `book_age_sec`（这一份簿记是什么时候读的、
   到现在几秒）；页面据此显示「簿记 N 秒前」；
3. 盘没变时仍走缓存 —— 用"这一份簿记真的读了几次盘"（`disk_reads`）证明。

## 四条判据

| 条 | 判据 | 测什么 |
|---|---|---|
| ① | `test_a_...`（正控，要修的） | 盘上 timer 从 pending → fired 后，同一进程的下一次读数必须跟上（`standby` ⇒ `silent`，`rows` 清空） |
| ② | `test_b_...`（正控，缓存不许丢） | 盘没变时连续 4 次读数只读一次盘（`disk_reads == 1`），且 `book_read_at` 不变 |
| ③ | `test_c_...`（反真空） | 摘掉 mtime 比对（把 `disk_changed` 打桩回"只看读过没读过"）⇒ ① 的同一笔读数必须变成待机，且 ① 的断言必须红 |
| ④ | `test_d_...` / `test_e_...` | 读数带年龄：年龄跟着钟走、盘不动就不重读；页面读数（`roster_face().states`）真的带着这两格 |

## 为什么 ③ 要打桩在 `disk_changed` 上

"摘掉 mtime 比对"的机器形态就是让 `load()` 重新变成"只看 `_loaded`"——
`disk_changed()` 正是那一处判定（`TimerBook.load` 的第一次分支）。把它打桩成恒 `False`，
簿记就回到改前"只读一次盘"的行为，而其余每一行代码都走真路径：于是 ③ 证明的是
"① 靠的是那一处比对"，不是"① 靠一个恒真的常量"。
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from agentflow import clock as C
from agentflow import conductor as CO
from agentflow.clockbookindex import _BookIndexMixin

#: 读者那一侧要判的那个代理（台账行只需要编号与状态：三态判定只读这两格）。
ROW: dict[str, str] = {"task_id": "t-000040", "status": "done"}

#: 假时钟的起点：让"簿记读入时刻"是确定的，不用睡眠造先后（AGENTS.md R5）。
START_WALL = "2026-01-01T00:00:00+00:00"


def _setup(tmp_path: Path) -> tuple[Path, object]:
    """一个空工作区 + 一台假时钟（`C.reset()` 同时清掉进程内簿记缓存）。"""
    root = tmp_path / "ws"
    root.mkdir(parents=True, exist_ok=True)
    C.reset()
    fake = C.FakeClock(wall=START_WALL, monotonic=1000.0)
    C.use(fake)
    return root, fake


def _arm(root: Path, *, after: float = 30.0) -> str:
    """起一条挂在 `t-000040` 名下的计时器（读者眼里这就是"它在等"）。"""
    timer = C.start_timer(root, reason="等子代理回来", after_sec=after,
                          to="t-000040", task_id="t-000040")
    return str(timer.timer_id)


def _read(root: Path) -> dict:
    """读者侧的一次读数：与页面同一条口径（`clock_waiters` + `agent_states`）。"""
    clock = CO.clock_waiters(root)
    cell = CO.agent_states([dict(ROW)], clock=clock).get("t-000040") or {}
    return {"clock": clock, "cell": cell,
            "ids": [str(r.get("id") or "") for r in (clock.get("rows") or [])]}


def _fire_on_disk(root: Path, timer_id: str) -> None:
    """模拟另一个进程把这条计时器落成 fired（只改盘，不碰本进程内存里的簿记）。

    走 `open(..., newline="\\n")` 与产品写盘同一档（R12）；写完 size 与 mtime_ns 都会变
    —— 两者任一变化都足以让 `(mtime_ns, size)` 这个身份变掉，这正是修法要的。
    """
    path = root / "out" / "clock" / "state.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    hit = False
    for row in doc.get("timers") or ():
        if str(row.get("timer_id") or "") == timer_id:
            row["state"] = "fired"
            row["fired_at"] = "2026-01-01T00:00:30+00:00"
            # `triggered_by` 落盘是逗号连接的串（不是数组）：数组会被 Timer.from_dict 拒掉。
            row["triggered_by"] = "target_closed"
            hit = True
            break
    assert hit, f"夹具前提：盘上那一条计时器不在 state.json 里（{timer_id}）"
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2, sort_keys=True)
    with open(path, encoding="utf-8") as f:
        again = json.load(f)
    got = [r for r in again.get("timers") or () if str(r.get("timer_id")) == timer_id]
    assert got and str(got[0].get("state")) == "fired", "夹具前提：盘上没写成 fired"


def _assert_follows_a_disk_fire(root: Path, timer_id: str) -> dict:
    """① 的正控断言本体（③ 打桩之后要它红，所以抽成函数）。

    返回两次读数，供调用方印证据。断言三件：
    1. 改前 `pending` ⇒ 读者读到 `standby`（夹具前提，不是结论）；
    2. 盘上 fired 之后，同一进程的下一次读数里 `rows` 是空、三态是 `silent`；
    3. 簿记确实被重读了（`disk_reads` 从 1 涨到 2）—— 这是"跟上"的机制证据。
    """
    book = C.book(root)
    before = _read(root)
    assert book.disk_reads == 1, f"夹具前提：第一份簿记应只读过一次盘（{book.disk_reads}）"
    assert before["ids"] == [timer_id], before["clock"]
    assert before["cell"].get("state") == "standby", before["cell"]

    _fire_on_disk(root, timer_id)

    after = _read(root)
    assert C.book(root) is book, "同一进程里 `book()` 必须还是同一份簿记（缓存没被换掉）"
    assert after["clock"].get("checked") is True, after["clock"]
    assert after["ids"] == [], (
        f"盘上已经 fired，读者还看见挂着：{after['clock'].get('rows')}")
    assert after["cell"].get("state") == "silent", (
        f"盘上已经 fired，三态还是 {after['cell'].get('state')!r}"
        f"（理由：{after['cell'].get('reason')!r}）")
    assert book.disk_reads == 2, (
        f"盘变过之后应当重读一次盘（读盘次数 {book.disk_reads}）")
    return {"before": before, "after": after}


# ====================================================================== ① 正控
def test_a_a_timer_that_fires_on_disk_reaches_the_same_process(tmp_path: Path) -> None:
    """① 盘上 pending → fired ⇒ 同一进程的下一次读数必须跟上（要修的）。"""
    root, fake = _setup(tmp_path)
    timer_id = _arm(root)
    got = _assert_follows_a_disk_fire(root, timer_id)
    # 同一份簿记里的状态也跟着换（不只是页面那一层）：
    assert C.book(root).get(timer_id) is not None
    assert C.book(root).get(timer_id).state == "fired", C.book(root).get(timer_id).row()
    # 时间线是"盘先变、读数后跟上"：盘上那一版是这一趟唯一的输入。
    assert got["after"]["clock"].get("book_age_sec") == 0.0, got["after"]["clock"]


# ====================================================================== ② 缓存仍在
def test_b_an_unchanged_disk_is_read_once_not_every_time(tmp_path: Path) -> None:
    """② 盘没变时仍走缓存：连续多次读数只读一次盘（不许"每次全量重读"）。"""
    root, fake = _setup(tmp_path)
    _arm(root)
    book = C.book(root)
    first = _read(root)
    reads = book.disk_reads
    assert reads == 1, f"第一次读数就该读一次盘（{reads}）"
    for _ in range(3):
        again = _read(root)
        assert again["ids"] == first["ids"], again["clock"]
        assert again["clock"].get("book_read_at") == first["clock"].get("book_read_at"), (
            "盘没变时不该重新读入（read_at 变了说明又读了一遍盘）")
        assert C.book(root) is book, "盘没变时簿记对象不许被换掉"
    assert book.disk_reads == 1, (
        f"盘一次都没变，却读了 {book.disk_reads} 次盘（每次全量重读会拖慢页面）")

    # 负控的另一半：盘真的变一次 ⇒ 读盘次数必须涨（否则 ② 会退化成"永远不读"）。
    _fire_on_disk(root, str(C.book(root).all()[0].timer_id))
    _read(root)
    assert book.disk_reads == 2, f"盘变了之后应当重读一次（{book.disk_reads}）"


# ====================================================================== ③ 反真空
def test_c_removing_the_mtime_comparison_turns_a_red(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """③ 反真空：摘掉盘身份比对 ⇒ ① 的同一笔读数变成"还挂着"，① 的断言必须红。"""
    root, fake = _setup(tmp_path)
    timer_id = _arm(root)
    # 打桩的形态就是改前的口径：`load()` 只看"读过没读过"，不比盘。
    monkeypatch.setattr(_BookIndexMixin, "disk_changed", lambda self: False)

    book = C.book(root)
    assert _read(root)["cell"].get("state") == "standby", "夹具前提：改前读者读到待机"
    _fire_on_disk(root, timer_id)
    # 打桩真的接上了：盘已经变了，可这一份簿记说"没变"。
    assert book.disk_changed() is False, "打桩没接上：`disk_changed` 还在比盘"
    assert book.disk_reads == 1, "打桩没接上：盘变了却还是重读了"

    with pytest.raises(AssertionError):
        _assert_follows_a_disk_fire(root, timer_id)


# ====================================================================== ④ 读数带年龄
def test_d_the_reading_carries_its_own_age(tmp_path: Path) -> None:
    """④ 年龄那两格：读入时刻是确定的、年龄跟着钟走、盘不动就不重读。"""
    root, fake = _setup(tmp_path)
    _arm(root)
    book = C.book(root)
    first = _read(root)["clock"]
    assert first.get("book_read_at") == "2026-01-01T00:00:00+00:00", first.get("book_read_at")
    assert first.get("book_age_sec") == 0.0, first.get("book_age_sec")

    # 换一台晚 5 秒的时钟（盘一个字节都没动）：年龄必须跟着钟走。
    reads = book.disk_reads
    C.use(C.FakeClock(wall="2026-01-01T00:00:05+00:00", monotonic=1005.0))
    later = _read(root)["clock"]
    assert later.get("book_read_at") == first.get("book_read_at"), (
        "盘没动，读入时刻不该变（变了说明又读了一遍盘）")
    assert later.get("book_age_sec") == 5.0, (
        f"年龄要跟着钟走：{later.get('book_age_sec')!r}")
    assert book.disk_reads == reads, "估年龄不该读盘"

    # 三态：一份还没读过的簿记，年龄是 None 与空串，不是 0。
    fresh = C.TimerBook(root).book_read_stamp()
    assert fresh == {"read_at": "", "book_age_sec": None}, fresh


def test_e_the_page_reading_carries_the_book_stamp(tmp_path: Path) -> None:
    """④ 页面那一份读数（`roster_face().states`）真的带着这两格（不是只加在时钟口上）。"""
    from agentflow.webui import readers as RD

    root, fake = _setup(tmp_path)
    _arm(root)
    # 名册目录不存在 ⇒ `roster_face` 走台账兜底那一档，而它同样读时钟（`fallback_clock`）。
    data = root / "data"
    data.mkdir(parents=True, exist_ok=True)
    with open(data / "tasks.json", "w", encoding="utf-8", newline="\n") as f:
        json.dump({"rows": [dict(ROW, kind="", role="B")]}, f, ensure_ascii=False)

    face = RD.roster_face(root)
    states = face.get("states") or {}
    assert isinstance(states, dict), states
    assert states.get("book_read_at") == "2026-01-01T00:00:00+00:00", states
    assert states.get("book_age_sec") == 0.0, states
    # 与四档同出一次读：节点那一格的三态也得是这里读出来的那一份簿记给的。
    node = next(n for n in face["nodes"] if n["task_id"] == "t-000040")
    assert node["state"] == "standby", node
