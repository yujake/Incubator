# -*- coding: utf-8 -*-
"""两个重读面的按盘失效缓存（`/api/package` 与 `/api/artifacts`）。

## 为什么要有这一层

真机 83 那趟（63 条命题 / 1.9MB artifacts）实测：`/api/package` 4.1–4.5 s、
`/api/artifacts` 1.2–1.7 s、`/api/state` 0.5 s。前两条的几秒全花在"现算"上
（七类扫描 + 台账 join + `closing.check_closing` 的八格门），而页面每翻一次就要等一次。
这两个面又恰好是只读的：同一份盘、同一批参数，算出来的就是同一份读数。

## 冷调用那几秒花在哪

冷调用 2.4 s 不是键太细、也不是被挤出 8 档：键只占 1.3%（410 个文件 + 事件序号），
大头在 `closing.check_closing`（一次调用把 11 MB 的会话读 9 遍，约占 71%），其余是
structure 与 acceptance。同一份静止的盘，第 2/3 次调用 37–46 ms、`cache.hit=true`；
`_MAX_ENTRIES=8` 而真正会进缓存的只有 `package` / `artifacts` / `run-digest` 三面
（`/api/evidence` 与 `/api/errors` 不走这一层），远没到淘汰线。要缩短冷调用，下一刀
在 `check_closing`；把读数写在这里，免得下一个人再把"冷启动 2.4 s"当成缓存失效的缺陷
重查一遍。

## 失效键：盘状态，不是时间

```text
key_sha = sha256(  schema ‖ face ‖ 归一化后的参数 ‖ 工作区路径 ‖ 事件流最后序号
                 ‖ Σ 相关文件(相对路径, mtime_ns, size) )
```

三条口径各自防一种假绿：

1. `mtime_ns` + 大小（不是"有没有变化"的布尔）：内容改回原样、`os.replace`
   换了个 inode、只 `touch` 一下 —— 键都会变。只看大小会漏掉"同长度的改写"，
   只看 mtime 会在粗粒度时间戳的盘上漏掉同一秒内的两次写。
2. 事件流最后序号（`data/events.jsonl` 尾行那个 `seq`）：门结论（八格、
   `can_close`）不许跨过一次事件序号 —— 事件一追加，键立刻变，下一次必然现算。
   它和 `mtime`/大小是两条独立的证据：事件流被追加、后又被截断成同样大小这种事
   在 `mtime` 上看不出来，序号上看得出来。
3. 没有 TTL。这一条是有意的，也是本项目反复在治的那类缺陷的反面：

   - TTL 会把"刚刚变过"的那一份盘读成旧值（`hit=true` 但读数是旧的）—— 那是假绿；
   - TTL 也会把"十分钟没变"的那一份盘重新现算一遍 —— 那是白等。

   盘没动就命中，盘一动就作废；时间本身不是失效依据。判据
   `tests/test_webui_face_cache.py::test_pure_elapsed_time_does_not_invalidate`
   与 `::test_touching_only_the_mtime_invalidates_the_key` 从两头钉住它。

## "相关文件"为什么是整棵工作区

这两个面读的不止固定那几份台账：`_annotate_ledger_rows` 会顺着台账行去读行里
写的那个路径（可以落在工作区任何地方），`closing` 还会读 `sessions/`、`out/roster/`、
`runs/`、`code/exp/`。列一份"相关文件白名单"的代价是：将来某个读者多读一处，
白名单不会跟着长，而症状是"盘变了、读数没变"——没有任何地方会报错。

所以这里取工作区里全部文件的 stat（`os.scandir` 递归，只 stat 不读内容）：
它是"相关文件集合"的一个保守超集 —— 多算进来的文件最多让缓存少命中一次，
少算进去的文件会让读数变旧。真机量到的代价：83 工作区 576 个文件约 20 ms，
而它换掉的是 4.4 s。另有一份工作区外的输入（`settings.json`，`package_face` 会读）
按同一个形状补进键里。

## 缓存里放什么、不放什么

- 放：读模型原样（`dict`），不落盘（只在进程内存里，最多 `_MAX_ENTRIES` 份）。
  只读纪律因此是结构性的：这一层连一个临时文件都不写。
- 不放：`tri == "unreadable"` 的整面读数。盘坏了是一种读数，但它更可能是"这一趟
  没查成"；把它按盘状态缓存住会把"重试一下就好了"变成"永远读不出来"，而那只
  需要一次权限/IO 抖动。所以坏读数不缓存（下一次照常现算），代价只是坏盘时慢。

## 命中/未命中怎么可观测

处理器把这一层回的 `cache` 三格并进响应顶层（`hit` / `key_sha` / `built_at`）：
`hit` 说这一趟是现算还是复用；`key_sha` 是这一份盘的身份（同一份盘必相同）；
`built_at` 是这份数据被算出来的那一刻（命中时照原样回，不重写 —— 否则它报的
就不是"数据几岁"）。`data` 本身在两条路上是同一份对象的同一次序列化，所以
"命中与不命中逐字节相同"不是靠"小心保持一致"，而是结构上只有一条拼装路径。

   ## 并发
  
   服务是 `ThreadingHTTPServer`：命中判定在锁内，现算在锁外。同一 `(face, key)`
   同时未命中时只让一个请求现算（single-flight），其余请求等它算完直接复用结果
   —— 多页面同时打开时不再各算一遍重读（2026-12-19 真机：12 片全量 + 真机并发下
   `/api/package` 单次 12–25 s，多页同时未命中会把各自等待推到 15 s 前端超时之上）。
   不同 key 的现算仍互不阻塞；缓存最多留 `_MAX_ENTRIES` 份，按最近使用淘汰。

## 与读模型契约的边界

`cache` 只加在 HTTP 响应上，不进 `package_face` / `artifacts_face` 的返回值：
`ui/src/types.ts` 的 `PackageView` / `ArtifactsView` 与那两个函数的键集合逐格对齐
（`test_webui_contracts.py` 的 C 条），读模型多一格就等于把契约与页面类型一起改坏。
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any, Callable, Mapping

__all__ = ["CACHE_FIELDS", "CACHE_SCHEMA", "cache_entry", "cached_face", "clear_cache",
           "disk_key", "last_event_seq"]

#: 键的格式版本。改了"哪些东西进键"就加一 —— 老条目自动不再命中。
CACHE_SCHEMA = 1

#: 响应里 `cache` 那一块的键（形状契约；判据逐格比对）。
CACHE_FIELDS = ("hit", "key_sha", "built_at")

#: 最多留几份读数（按最近使用淘汰；正常页面用不到两份以上）。
_MAX_ENTRIES = 8

#: 读事件流尾巴的上限：只要最后一条可解析记录的 `seq`，不看整份日志。
_EVENT_TAIL_BYTES = 64 * 1024

#: `(面, key_sha) -> {"data": 读模型, "built_at": 建好的时刻}`；进程内存，不落盘。
_ENTRIES: "OrderedDict[tuple[str, str], dict[str, Any]]" = OrderedDict()

#: 命中判定/写入的锁。现算刻意不在锁内（慢的那一次不阻塞别的请求）。
_LOCK = threading.Lock()


class _Flight:
    """同一个 `(face, key)` 的一次现算：领跑者算完把结果/异常交给等待者。"""

    __slots__ = ("event", "result", "error")

    def __init__(self) -> None:
        self.event = threading.Event()
        self.result: tuple[dict[str, Any], dict[str, Any]] | None = None
        self.error: BaseException | None = None


#: `(face, key_sha) -> 正在进行的现算`。命中判定/登记在 `_LOCK` 内；算在锁外。
_INFLIGHT: "dict[tuple[str, str], _Flight]" = {}


# ====================================================================== 小工具
def _now_iso() -> str:
    """UTC 秒级时间（与 `package_face` 的 `generated_at` / `cachectl` 同一格式）。"""
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _canonical(obj: Any) -> bytes:
    """一份稳定的字节串（键排序、UTF-8；参数里出现怪对象时按 `str` 收）。"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")


def _settings_entry() -> tuple[str, int, int] | None:
    """工作区外那份 `settings.json` 的 stat（`package_face` 会读它）。

    它落在工程根而不是工作区里，所以整棵工作区的那一趟扫不到它；不补进来的话，
    改了设置而盘上别处没动，`/api/package` 会一直命中旧读数。取不到路径（判据注入的
    环境映射里没有这一档、或包被搬走了）就返回 `None` —— 不是错误：这一层只是少了
    一份输入，不因此拒绝缓存。
    """
    try:
        from .. import settings as S

        path = Path(S.settings_path())
    except Exception:  # noqa: BLE001 —— 拿不到路径只是少一份输入，不是"读不成"
        return None
    try:
        info = path.stat()
    except OSError:
        # 文件不在：用一个"缺席"哨兵占位。将来它被建出来 ⇒ 这一格从缺席变成 stat，
        # 键自然就变了（不占位的话"从无到有"在键里看不出来）。
        return ("<settings.json:absent>", -1, -1)
    return ("<settings.json>", info.st_mtime_ns, info.st_size)


def last_event_seq(root: str | Path) -> int:
    """`data/events.jsonl` 最后一条可解析记录的 `seq`（没有/读不成 ⇒ 0）。

    只读尾巴 `_EVENT_TAIL_BYTES` 字节：事件流真机上已经 5.6MB，而"最后序号"只需要
    最后几行。尾巴里恰好只有半行（写者正在追加）时往前找上一条可解析的 —— 那一趟的
    大小/mtime 已经变了，所以键照样会变；这里不猜一个假序号。
    """
    path = Path(str(root)) / "data" / "events.jsonl"
    try:
        with path.open("rb") as handle:
            handle.seek(0, os.SEEK_END)
            size = handle.tell()
            if size <= 0:
                return 0
            handle.seek(max(0, size - _EVENT_TAIL_BYTES), os.SEEK_SET)
            raw = handle.read()
    except OSError:
        return 0
    for line in reversed(raw.decode("utf-8", errors="replace").splitlines()):
        line = line.strip()
        if not line:
            continue
        try:
            doc = json.loads(line)
        except ValueError:
            continue
        if isinstance(doc, dict):
            try:
                return int(doc.get("seq") or 0)
            except (TypeError, ValueError):
                continue
    return 0


def _scan_files(root: Path) -> list[tuple[str, int, int]]:
    """工作区里每个文件的 `(相对路径, mtime_ns, size)`（只 stat，不读内容）。

    递归不跟目录符号链接（`is_dir(follow_symlinks=False)`）：工作区里挂一个指回
    祖先的链接时，"读一次页面"不会变成"走不完的树"。链接本身按文件记 stat
    （`follow_symlinks=True`），所以链接目标那一份的大小/时间变了键也会变。
    读不成的目录/文件各留一个哨兵元组：`-1` 不是"时间很早"，是"这一格没读成" ——
    它照样进键，于是"读不成 → 读得成"这件事也会让缓存作废。
    """
    out: list[tuple[str, int, int]] = []
    root_s = str(root)
    base = root_s if root_s.endswith(os.sep) else root_s + os.sep
    stack = [root_s]

    def _rel_of(path: str) -> str:
        """`path` 的工作区相对路径（快路径只省掉一次 `normpath`，判定不变）。"""
        # `os.scandir` 给的 `entry.path` 就是"上一层路径 + 分隔符 + 名字"，而栈里
        # 每一层都是从根那一趟拼下来的 ⇒ 它必以 `base` 开头。不是的话（根自身带
        # `..` / 空串一类的怪写法）退回标准算法 —— 两种算法给出同一个串。
        return path[len(base):] if path.startswith(base) else os.path.relpath(path, root_s)

    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(entry.path)
                            continue
                        info = entry.stat(follow_symlinks=True)
                    except OSError:
                        out.append((_rel_of(entry.path), -1, -1))
                        continue
                    out.append((_rel_of(entry.path), info.st_mtime_ns, info.st_size))
        except OSError:
            out.append((os.path.relpath(current, root_s), -1, -2))
    # 相对路径在一次扫描里互不相同 ⇒ 按整行排与按第一格排是同一个次序。
    out.sort()
    return out


# ====================================================================== 键
def disk_key(face: str, root: str | Path,
             params: Mapping[str, Any]) -> tuple[str, int, int]:
    """算一份读数的失效键：`(key_sha, 文件数, 事件流最后序号)`。

    返回文件数与序号只为可观测/判据用；进键的是它们参与拼出来的那个 sha256。
    """
    root_p = Path(str(root))
    files = _scan_files(root_p)
    extra = _settings_entry()
    if extra is not None:
        files.append(extra)
    seq = last_event_seq(root_p)
    # 键的字节串一次拼好、一次 `update`：字段序列与逐段 `update` 逐字节相同
    # （`sha256` 只看喂进去的字节流），省掉每个文件四次跨语言调用。
    parts = [b"agentflow.webui.facecache\0", str(CACHE_SCHEMA).encode("ascii"),
             b"\0", str(face).encode("utf-8"), b"\0", _canonical(dict(params)),
             b"\0", os.fsencode(str(root_p)), b"\0", str(seq).encode("ascii"), b"\n"]
    for rel, mtime_ns, size in files:
        parts.append(os.fsencode(rel))
        parts.append(b"\0")
        parts.append(str(mtime_ns).encode("ascii"))
        parts.append(b"\0")
        parts.append(str(size).encode("ascii"))
        parts.append(b"\n")
    return hashlib.sha256(b"".join(parts)).hexdigest(), len(files), seq


# ====================================================================== 入口
def cache_entry(face: str, key_sha: str) -> dict[str, Any] | None:
    """这一次的缓存条目（没有 ⇒ `None`）；只给判据/诊断看，不参与响应拼装。"""
    with _LOCK:
        return _ENTRIES.get((face, key_sha))


def clear_cache() -> None:
    """清空本进程的缓存（判据用；正常服务没有调用点）。"""
    with _LOCK:
        _ENTRIES.clear()


def _wait_leader(flight: _Flight, *, where: str) -> None:
    """等 single-flight 的领跑者：阻塞由事件完成，耗时记进主时钟账（普查可核）。"""
    started = time.monotonic()
    flight.event.wait()
    try:
        from .. import clockwaits as _CW
        _CW.note_wait(time.monotonic() - started,
                      "singleflight 等待领跑者算完同一份读模型",
                      kind="singleflight", where=where)
    except Exception:  # noqa: BLE001 —— 记账失败不改变等待结果
        pass


def cached_face(face: str, root: str | Path, params: Mapping[str, Any],
             compute: Callable[[], dict[str, Any]]) -> tuple[dict[str, Any],
                                                             dict[str, Any]]:
    """取一份读模型：命中就直接回，未命中就 `compute()` 现算并按盘状态存住。

    返回 `(读模型, cache 元数据)`；元数据三格见 :data:`CACHE_FIELDS`。
    `compute()` 抛异常时不写缓存、异常原样上抛（读端的 500/三态由调用方那层管）。
    """
    key_sha, _files, _seq = disk_key(face, root, params)
    ident = (face, key_sha)
    with _LOCK:
        entry = _ENTRIES.get(ident)
        if entry is not None:
            _ENTRIES.move_to_end(ident)
            return entry["data"], {"hit": True, "key_sha": key_sha,
                                   "built_at": str(entry["built_at"])}
        flight = _INFLIGHT.get(ident)
        if flight is None:
            flight = _Flight()
            _INFLIGHT[ident] = flight
            leader = True
        else:
            leader = False
    if not leader:
        # 同一份盘的另一个请求正在算：等它，不重复读盘；领跑者抛了同样上抛。
        _wait_leader(flight, where="facecache.cached_face")
        if flight.error is not None:
            raise flight.error
        assert flight.result is not None
        data, meta = flight.result
        return data, {**meta, "hit": True}
    try:
        # 一次读快照：check_closing 的 29 格读数会反复问同一批全工作区扫描
        # （pending 台账 / 签病理 / fault 指纹）；快照只在本次现算内有效，
        # 不跨请求缓存，盘变即下一请求重算。
        from .. import readscope as _RS
        with _RS.scope():
            data = compute()
        built_at = _now_iso()
        # 坏读数按盘状态缓存住会把一次 IO 抖动变成"永远读不出来"；只缓存查成了的。
        if isinstance(data, dict) and str(data.get("tri") or "") != "unreadable":
            with _LOCK:
                _ENTRIES[ident] = {"data": data, "built_at": built_at}
                _ENTRIES.move_to_end(ident)
                while len(_ENTRIES) > _MAX_ENTRIES:
                    _ENTRIES.popitem(last=False)
        meta = {"hit": False, "key_sha": key_sha, "built_at": built_at}
        flight.result = (data, meta)
        return data, meta
    except BaseException as exc:
        flight.error = exc
        raise
    finally:
        with _LOCK:
            if _INFLIGHT.get(ident) is flight:
                _INFLIGHT.pop(ident, None)
        flight.event.set()


# ============================================================ 浏览器轮询合并
#: 浏览器轮询（带 `Sec-Fetch-Mode` 的 fetch）的合并窗口。多页面同时开着时，
#: 老页面会在每条 SSE 事件上重取 `/api/live`、`/api/chat`、`/api/budget`；
#: 同一窗口里的重复 GET 只算一次，旧页面刷新前也不会把单进程 web 打满。
#: 只对浏览器 fetch 生效：CLI/判据/Python 客户端不带这个头，保持逐次现算。
_POLL_TTL_S = 5.0
_POLLS: "OrderedDict[tuple[Any, ...], tuple[float, dict[str, Any]]]" = OrderedDict()
_POLL_LOCK = threading.Lock()
_POLL_FLIGHTS: "dict[tuple[Any, ...], _Flight]" = {}


def browser_poll(handler: Any, key: tuple[Any, ...],
                 compute: Callable[[], dict[str, Any]], *,
                 ttl_s: float = _POLL_TTL_S) -> dict[str, Any]:
    """浏览器 GET 的短窗合并：同 key 在 `ttl_s` 内复用上次结果；同一 key 的并发只算一次。"""
    try:
        headers = handler.headers
        mode = str(headers.get("Sec-Fetch-Mode", "") or "")
        ua = str(headers.get("User-Agent", "") or "")
    except Exception:  # noqa: BLE001 —— 没头就是非浏览器，逐次现算
        mode = ""
        ua = ""
    # 现代浏览器 fetch 带 Sec-Fetch-Mode；更老的页面/客户端可能只有 Mozilla UA。
    # 两条任一命中即按浏览器轮询合并；Python/CLI 判据两者都没有，逐次现算。
    if not mode and "Mozilla/" not in ua:
        return compute()
    now = time.monotonic()
    with _POLL_LOCK:
        hit = _POLLS.get(key)
        if hit is not None and now - hit[0] <= ttl_s:
            _POLLS.move_to_end(key)
            return hit[1]
        flight = _POLL_FLIGHTS.get(key)
        if flight is None:
            flight = _Flight()
            _POLL_FLIGHTS[key] = flight
            leader = True
        else:
            leader = False
    if not leader:
        _wait_leader(flight, where="facecache.browser_poll")
        if flight.error is not None:
            raise flight.error
        assert flight.result is not None
        return flight.result[0]
    try:
        data = compute()
        with _POLL_LOCK:
            _POLLS[key] = (time.monotonic(), data)
            _POLLS.move_to_end(key)
            while len(_POLLS) > 24:
                _POLLS.popitem(last=False)
        flight.result = (data, {})
        return data
    except BaseException as exc:
        flight.error = exc
        raise
    finally:
        with _POLL_LOCK:
            if _POLL_FLIGHTS.get(key) is flight:
                _POLL_FLIGHTS.pop(key, None)
        flight.event.set()


def _clear_browser_polls() -> None:
    """清空浏览器轮询合并缓存（判据用）。"""
    with _POLL_LOCK:
        _POLLS.clear()
